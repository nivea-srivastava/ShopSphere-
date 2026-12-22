from httpx import AsyncClient


async def _register(client: AsyncClient, email: str, role: str = "customer") -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Test User", "password": "Password123!", "role": role},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_catalog_seed_and_optimistic_locking(client: AsyncClient) -> None:
    products = (await client.get("/api/v1/products")).json()
    assert len(products) >= 6

    vendor = await _register(client, "seller@shopsphere.dev", role="vendor")
    hdr = {"Authorization": f"Bearer {vendor['access_token']}"}

    created = (
        await client.post(
            "/api/v1/products",
            json={
                "name": "Limited GPU",
                "category": "Electronics",
                "description": "High-demand flash sale GPU.",
                "price_cents": 99900,
                "flash_price_cents": 69900,
                "is_flash_sale": True,
                "stock": 5,
            },
            headers=hdr,
        )
    ).json()
    assert created["version"] == 1

    # Valid update increments version to 2
    updated = await client.patch(
        f"/api/v1/products/{created['id']}",
        json={"stock": 10, "expected_version": 1},
        headers=hdr,
    )
    assert updated.status_code == 200
    assert updated.json()["version"] == 2

    # Stale update with old version=1 MUST fail with 409 Optimistic Lock Conflict!
    stale = await client.patch(
        f"/api/v1/products/{created['id']}",
        json={"stock": 99, "expected_version": 1},
        headers=hdr,
    )
    assert stale.status_code == 409


async def test_flash_sale_idempotent_checkout_saga_rollback_and_analytics(
    client: AsyncClient,
) -> None:
    buyer = await _register(client, "buyer@shopsphere.dev", role="customer")
    buyer_hdr = {"Authorization": f"Bearer {buyer['access_token']}"}

    products = (await client.get("/api/v1/products?flash_only=true")).json()
    flash_item = products[0]
    initial_stock = flash_item["stock"]

    # Add 2 units to Redis cart
    cart = (
        await client.put(
            "/api/v1/cart/items",
            json={"product_id": flash_item["id"], "quantity": 2},
            headers=buyer_hdr,
        )
    ).json()
    assert cart["item_count"] == 2

    # 1. Test Saga Compensating Rollback on simulated payment failure
    failed_order = (
        await client.post(
            "/api/v1/orders/checkout",
            json={"simulate_payment_failure": True},
            headers={**buyer_hdr, "Idempotency-Key": "fail-key-1"},
        )
    ).json()
    assert failed_order["status"] == "cancelled_refunded"
    assert any(s["step"] == "inventory.compensated_released" for s in failed_order["saga_log"])

    # Stock MUST be restored after Saga compensation!
    after_rollback = (await client.get(f"/api/v1/products/{flash_item['id']}")).json()
    assert after_rollback["stock"] == initial_stock

    # 2. Test Successful Idempotent Checkout with Coupon SAVE20
    order1 = (
        await client.post(
            "/api/v1/orders/checkout",
            json={"coupon_code": "SAVE20", "simulate_payment_failure": False},
            headers={**buyer_hdr, "Idempotency-Key": "order-idem-1"},
        )
    ).json()
    assert order1["status"] == "paid"
    assert order1["discount_cents"] > 0

    # Duplicate checkout with same Idempotency-Key returns exact same order without double-charging!
    order1_dup = (
        await client.post(
            "/api/v1/orders/checkout",
            json={"coupon_code": "SAVE20", "simulate_payment_failure": False},
            headers={**buyer_hdr, "Idempotency-Key": "order-idem-1"},
        )
    ).json()
    assert order1_dup["id"] == order1["id"]

    # Stock deducted once
    after_buy = (await client.get(f"/api/v1/products/{flash_item['id']}")).json()
    assert after_buy["stock"] == initial_stock - 2

    # Transactional Outbox recorded both events
    outbox = (await client.get("/api/v1/orders/outbox", headers=buyer_hdr)).json()
    assert len(outbox) >= 2

    # Review updates denormalized rating
    rev = await client.post(
        f"/api/v1/products/{flash_item['id']}/reviews",
        json={"rating": 5, "comment": "Super fast flash-sale checkout!"},
        headers=buyer_hdr,
    )
    assert rev.status_code == 201

    # Demo Vendor Analytics shows the paid order revenue
    vendor_login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "vendor@shopsphere.dev", "password": "VendorPass123!"},
        )
    ).json()
    stats = (
        await client.get(
            "/api/v1/vendor/analytics",
            headers={"Authorization": f"Bearer {vendor_login['access_token']}"},
        )
    ).json()
    assert stats["total_orders"] >= 1
    assert stats["total_units_sold"] >= 2
