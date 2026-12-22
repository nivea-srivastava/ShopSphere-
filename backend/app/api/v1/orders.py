import asyncio
import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.api.v1.cart import calculate_coupon_discount
from app.core.exceptions import AppException
from app.core.kafka import kafka_bus
from app.core.redis import redis_manager
from app.db.session import get_db
from app.models import Coupon, Order, OrderItem, OrderStatus, OutboxEvent, Product, User

router = APIRouter(prefix="/orders", tags=["Checkout, Saga, Outbox & Live SSE Tracking"])


class CheckoutRequest(BaseModel):
    coupon_code: str | None = None
    simulate_payment_failure: bool = False  # Lets recruiters test Saga compensating rollback live!


class OrderItemOut(BaseModel):
    id: str
    product_id: str | None
    product_name: str
    unit_price_cents: int
    quantity: int

    model_config = {"from_attributes": True}


class OrderOut(BaseModel):
    id: str
    status: str
    subtotal_cents: int
    discount_cents: int
    total_cents: int
    coupon_code: str | None
    saga_log: list[dict]
    items: list[OrderItemOut]
    created_at: datetime

    model_config = {"from_attributes": True}


class OutboxEventOut(BaseModel):
    id: str
    aggregate_type: str
    aggregate_id: str
    topic: str
    status: str
    payload: dict
    created_at: datetime

    model_config = {"from_attributes": True}


@router.post("/checkout", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def checkout(
    payload: CheckoutRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderOut:
    """
    Production-Grade Checkout Flow:
    1. Idempotency-Key check (prevents duplicate orders on retries/double-clicks)
    2. Redis Distributed Lock per user (prevents concurrent checkout race conditions)
    3. Atomic Redis Flash-Sale Lua reservation + PostgreSQL `SELECT ... FOR UPDATE`
    4. Strategy-Pattern Coupon discount
    5. Transactional Outbox event written in the SAME ACID transaction
    6. Saga Execution: Payment -> Paid OR Compensating Stock Rollback on failure!
    """
    # 1. Idempotency check
    if idempotency_key:
        existing_order = (
            await db.execute(
                select(Order)
                .options(selectinload(Order.items))
                .where(Order.idempotency_key == idempotency_key, Order.user_id == user.id)
            )
        ).scalar_one_or_none()
        if existing_order:
            return OrderOut.model_validate(existing_order)

    # 2. Acquire Distributed Lock
    lock_token = await redis_manager.acquire_lock(f"checkout:{user.id}", ttl_ms=10_000)
    if not lock_token:
        raise AppException(
            status.HTTP_409_CONFLICT,
            "Checkout In Progress",
            "Another checkout is already being processed for your account.",
        )

    reserved_flash: list[tuple[str, int]] = []
    try:
        raw_cart = await redis_manager.cart_get(user.id)
        if not raw_cart:
            raise AppException(status.HTTP_400_BAD_REQUEST, "Empty Cart", "Your cart is empty.")

        product_ids = list(raw_cart.keys())
        stmt = select(Product).where(Product.id.in_(product_ids))
        bind = db.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update()  # Pessimistic row lock on Postgres!

        products = (await db.execute(stmt)).scalars().all()
        by_id = {p.id: p for p in products}

        subtotal_cents = 0
        order_items: list[OrderItem] = []

        # 3. Reserve Flash-Sale stock atomically in Redis + deduct DB stock
        for pid, qty in raw_cart.items():
            product = by_id.get(pid)
            if not product:
                raise AppException(404, "Product Missing", f"Product {pid} no longer exists.")

            if product.is_flash_sale:
                ok, remaining = await redis_manager.flash_reserve(pid, qty, product.stock)
                if not ok:
                    raise AppException(
                        status.HTTP_409_CONFLICT,
                        "Flash Sale Sold Out",
                        f"'{product.name}' only has {remaining} flash-sale units left!",
                    )
                reserved_flash.append((pid, qty))

            if product.stock < qty:
                raise AppException(
                    status.HTTP_409_CONFLICT,
                    "Out of Stock",
                    f"Only {product.stock} units of '{product.name}' available.",
                )
            product.stock -= qty
            product.version += 1

            unit_price = (
                product.flash_price_cents
                if (product.is_flash_sale and product.flash_price_cents)
                else product.price_cents
            )
            subtotal_cents += unit_price * qty
            order_items.append(
                OrderItem(
                    product_id=product.id,
                    vendor_id=product.vendor_id,
                    product_name=product.name,
                    unit_price_cents=unit_price,
                    quantity=qty,
                )
            )

        # 4. Apply optional Coupon
        discount_cents = 0
        applied_code: str | None = None
        if payload.coupon_code:
            coupon = (
                await db.execute(
                    select(Coupon).where(
                        Coupon.code == payload.coupon_code.upper().strip(),
                        Coupon.is_active.is_(True),
                    )
                )
            ).scalar_one_or_none()
            if not coupon or coupon.used_count >= coupon.max_uses:
                raise AppException(
                    400, "Invalid Coupon", f"Coupon '{payload.coupon_code}' is invalid."
                )
            discount_cents = calculate_coupon_discount(coupon, subtotal_cents)
            coupon.used_count += 1
            applied_code = coupon.code

        total_cents = max(subtotal_cents - discount_cents, 0)
        now_iso = datetime.now(UTC).isoformat()

        saga_log = [
            {"step": "inventory.reserved", "status": "ok", "at": now_iso},
            {"step": "order.created", "status": "ok", "at": now_iso},
        ]

        # 5. Execute Payment Step + Compensating Transaction if payment fails!
        if payload.simulate_payment_failure:
            # COMPENSATING SAGA ROLLBACK: Restore DB stock & Redis flash-sale stock!
            for item in order_items:
                p = by_id.get(item.product_id or "")
                if p:
                    p.stock += item.quantity
                    p.version += 1
            for pid, qty in reserved_flash:
                await redis_manager.flash_release(pid, qty)
            reserved_flash.clear()

            final_status = OrderStatus.CANCELLED_REFUNDED
            saga_log.append({"step": "payment.failed", "status": "failed", "at": now_iso})
            saga_log.append(
                {"step": "inventory.compensated_released", "status": "rolled_back", "at": now_iso}
            )
            event_topic = "payment.failed"
        else:
            final_status = OrderStatus.PAID
            saga_log.append({"step": "payment.succeeded", "status": "ok", "at": now_iso})
            event_topic = "order.paid"

        order = Order(
            user_id=user.id,
            idempotency_key=idempotency_key,
            status=final_status,
            subtotal_cents=subtotal_cents,
            discount_cents=discount_cents,
            total_cents=total_cents,
            coupon_code=applied_code,
            saga_log=saga_log,
            items=order_items,
        )
        db.add(order)
        await db.flush()

        # 6. Transactional Outbox Event (same ACID commit!)
        outbox = OutboxEvent(
            aggregate_type="Order",
            aggregate_id=order.id,
            topic=event_topic,
            payload={
                "order_id": order.id,
                "user_id": user.id,
                "status": order.status,
                "total_cents": order.total_cents,
            },
            status="pending",
        )
        db.add(outbox)
        await db.flush()

        # Relay to Kafka & SSE subscribers
        published = await kafka_bus.publish(event_topic, order.id, outbox.payload)
        outbox.status = "published_kafka" if published else "processed_inprocess"
        outbox.published_at = datetime.now(UTC)

        if not payload.simulate_payment_failure:
            await redis_manager.cart_clear(user.id)

        return OrderOut.model_validate(order)
    except Exception:
        for pid, qty in reserved_flash:
            await redis_manager.flash_release(pid, qty)
        raise
    finally:
        await redis_manager.release_lock(f"checkout:{user.id}", lock_token)


@router.get("", response_model=list[OrderOut])
async def list_my_orders(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OrderOut]:
    rows = (
        (
            await db.execute(
                select(Order)
                .options(selectinload(Order.items))
                .where(Order.user_id == user.id)
                .order_by(desc(Order.created_at))
            )
        )
        .scalars()
        .all()
    )
    return [OrderOut.model_validate(o) for o in rows]


@router.get("/outbox", response_model=list[OutboxEventOut])
async def list_outbox_events(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OutboxEventOut]:
    rows = (
        (await db.execute(select(OutboxEvent).order_by(desc(OutboxEvent.created_at)).limit(30)))
        .scalars()
        .all()
    )
    return [OutboxEventOut.model_validate(e) for e in rows]


@router.get("/{order_id}/events")
async def stream_order_tracking_sse(order_id: str) -> StreamingResponse:
    """Server-Sent Events (SSE) live stream for real-time order tracking."""

    async def _event_stream():
        q = kafka_bus.subscribe_sse(order_id)
        try:
            yield f"data: {json.dumps({'type': 'connected', 'order_id': order_id})}\n\n"
            for _ in range(3):
                try:
                    evt = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"data: {json.dumps(evt)}\n\n"
                except TimeoutError:
                    yield f"data: {json.dumps({'type': 'heartbeat', 'order_id': order_id})}\n\n"
        finally:
            kafka_bus.unsubscribe_sse(order_id, q)

    return StreamingResponse(_event_stream(), media_type="text/event-stream")
