from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import redis_manager
from app.core.security import hash_password
from app.models import Coupon, Product, User, UserRole

DEMO_PRODUCTS = [
    {
        "name": "Apex Mechanical Keyboard 75%",
        "slug": "apex-mechanical-keyboard-75",
        "category": "Electronics",
        "description": "Hot-swappable aluminum wireless mechanical keyboard with tactile switches and RGB.",
        "price_cents": 14900,
        "flash_price_cents": 8900,
        "is_flash_sale": True,
        "stock": 15,
        "avg_rating": 4.9,
        "review_count": 42,
    },
    {
        "name": "Nebula ANC Studio Headphones",
        "slug": "nebula-anc-studio-headphones",
        "category": "Audio",
        "description": "45-hour battery hybrid active noise-cancelling headphones with spatial audio.",
        "price_cents": 24900,
        "flash_price_cents": 15900,
        "is_flash_sale": True,
        "stock": 10,
        "avg_rating": 4.8,
        "review_count": 31,
    },
    {
        "name": "ProDesk Ergonomic Monitor Arm",
        "slug": "prodesk-ergonomic-monitor-arm",
        "category": "Workspace",
        "description": "Gas-spring dual monitor mount supporting up to 34-inch ultrawide displays.",
        "price_cents": 8900,
        "flash_price_cents": None,
        "is_flash_sale": False,
        "stock": 40,
        "avg_rating": 4.7,
        "review_count": 19,
    },
    {
        "name": "AeroCharge 100W GaN Charger",
        "slug": "aerocharge-100w-gan-charger",
        "category": "Electronics",
        "description": "4-port USB-C PD 3.1 compact GaN fast charger for laptops and phones.",
        "price_cents": 5900,
        "flash_price_cents": None,
        "is_flash_sale": False,
        "stock": 85,
        "avg_rating": 4.6,
        "review_count": 64,
    },
    {
        "name": "Nomad 28L Waterproof Tech Backpack",
        "slug": "nomad-28l-waterproof-tech-backpack",
        "category": "Travel",
        "description": "Ballistic nylon commuter backpack with suspended 16-inch laptop compartment.",
        "price_cents": 12900,
        "flash_price_cents": None,
        "is_flash_sale": False,
        "stock": 30,
        "avg_rating": 4.8,
        "review_count": 27,
    },
    {
        "name": "Lumina 4K Desk Webcam",
        "slug": "lumina-4k-desk-webcam",
        "category": "Workspace",
        "description": "Sony STARVIS sensor 4K60 webcam with hardware privacy shutter and dual mics.",
        "price_cents": 16900,
        "flash_price_cents": None,
        "is_flash_sale": False,
        "stock": 25,
        "avg_rating": 4.5,
        "review_count": 14,
    },
]


async def seed_demo_data(db: AsyncSession) -> None:
    """Idempotent seed so visitors immediately see a realistic storefront + coupons."""
    existing = (
        await db.execute(select(User).where(User.email == "vendor@shopsphere.dev"))
    ).scalar_one_or_none()
    if existing:
        return

    vendor = User(
        email="vendor@shopsphere.dev",
        full_name="ShopSphere Official Store",
        hashed_password=hash_password("VendorPass123!"),
        role=UserRole.VENDOR,
    )
    db.add(vendor)
    await db.flush()

    for item in DEMO_PRODUCTS:
        product = Product(vendor_id=vendor.id, **item)
        db.add(product)
        await db.flush()
        if product.is_flash_sale:
            await redis_manager.flash_seed_stock(product.id, product.stock)

    db.add_all(
        [
            Coupon(
                code="SAVE20",
                discount_type="percentage",
                discount_value=20,
                min_order_cents=5000,
                max_uses=500,
            ),
            Coupon(
                code="FLAT25",
                discount_type="fixed_cents",
                discount_value=2500,
                min_order_cents=10000,
                max_uses=500,
            ),
        ]
    )
    await db.commit()
