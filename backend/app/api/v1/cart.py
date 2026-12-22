from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.exceptions import AppException
from app.core.redis import redis_manager
from app.db.session import get_db
from app.models import Coupon, Product, User

router = APIRouter(prefix="/cart", tags=["Redis Shopping Cart & Coupons"])


class CartItemUpdate(BaseModel):
    product_id: str
    quantity: int = Field(ge=0, le=50)


class CartItemOut(BaseModel):
    product_id: str
    name: str
    unit_price_cents: int
    quantity: int
    line_total_cents: int
    is_flash_sale: bool
    available_stock: int


class CartResponse(BaseModel):
    items: list[CartItemOut]
    subtotal_cents: int
    item_count: int


class CouponPreviewOut(BaseModel):
    code: str
    discount_type: str
    discount_cents: int
    final_total_cents: int


def calculate_coupon_discount(coupon: Coupon, subtotal_cents: int) -> int:
    """Strategy Pattern for discount calculation."""
    if subtotal_cents < coupon.min_order_cents:
        raise AppException(
            status.HTTP_400_BAD_REQUEST,
            "Minimum Order Not Met",
            f"Coupon {coupon.code} requires a minimum subtotal of ${coupon.min_order_cents / 100:.2f}.",
        )
    if coupon.discount_type == "percentage":
        return int(round(subtotal_cents * (float(coupon.discount_value) / 100.0)))
    return min(int(coupon.discount_value), subtotal_cents)


async def _hydrate_cart(user_id: str, db: AsyncSession) -> CartResponse:
    raw = await redis_manager.cart_get(user_id)
    if not raw:
        return CartResponse(items=[], subtotal_cents=0, item_count=0)

    products = (
        (await db.execute(select(Product).where(Product.id.in_(list(raw.keys()))))).scalars().all()
    )
    by_id = {p.id: p for p in products}
    items: list[CartItemOut] = []
    subtotal = 0
    count = 0
    for pid, qty in raw.items():
        p = by_id.get(pid)
        if not p or qty <= 0:
            continue
        price = p.flash_price_cents if (p.is_flash_sale and p.flash_price_cents) else p.price_cents
        line_total = price * qty
        subtotal += line_total
        count += qty
        items.append(
            CartItemOut(
                product_id=p.id,
                name=p.name,
                unit_price_cents=price,
                quantity=qty,
                line_total_cents=line_total,
                is_flash_sale=p.is_flash_sale,
                available_stock=p.stock,
            )
        )
    return CartResponse(items=items, subtotal_cents=subtotal, item_count=count)


@router.get("", response_model=CartResponse)
async def get_cart(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> CartResponse:
    return await _hydrate_cart(user.id, db)


@router.put("/items", response_model=CartResponse)
async def set_cart_item(
    payload: CartItemUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartResponse:
    product = await db.get(Product, payload.product_id)
    if not product:
        raise AppException(404, "Product Not Found", "Product does not exist.")
    if payload.quantity > product.stock:
        raise AppException(400, "Insufficient Stock", f"Only {product.stock} left in stock.")
    await redis_manager.cart_set_item(user.id, payload.product_id, payload.quantity)
    return await _hydrate_cart(user.id, db)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def clear_cart(user: User = Depends(get_current_user)) -> None:
    await redis_manager.cart_clear(user.id)


@router.get("/coupon/{code}", response_model=CouponPreviewOut)
async def preview_coupon(
    code: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CouponPreviewOut:
    cart = await _hydrate_cart(user.id, db)
    coupon = (
        await db.execute(
            select(Coupon).where(Coupon.code == code.upper().strip(), Coupon.is_active.is_(True))
        )
    ).scalar_one_or_none()
    if not coupon or coupon.used_count >= coupon.max_uses:
        raise AppException(404, "Invalid Coupon", f"Coupon '{code}' is invalid or exhausted.")
    discount = calculate_coupon_discount(coupon, cart.subtotal_cents)
    return CouponPreviewOut(
        code=coupon.code,
        discount_type=coupon.discount_type,
        discount_cents=discount,
        final_total_cents=max(cart.subtotal_cents - discount, 0),
    )
