import re
from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import asc, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.core.exceptions import AppException
from app.core.redis import redis_manager
from app.db.session import get_db
from app.models import Product, Review, User, UserRole

router = APIRouter(prefix="/products", tags=["Catalog, Flash Sales & Reviews"])


class ProductCreate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    category: str = Field(min_length=2, max_length=64)
    description: str = Field(min_length=5)
    price_cents: int = Field(gt=0)
    flash_price_cents: int | None = Field(default=None, gt=0)
    is_flash_sale: bool = False
    stock: int = Field(ge=0)
    image_url: str | None = None


class ProductUpdate(BaseModel):
    name: str | None = None
    price_cents: int | None = Field(default=None, gt=0)
    flash_price_cents: int | None = None
    is_flash_sale: bool | None = None
    stock: int | None = Field(default=None, ge=0)
    expected_version: int = Field(ge=1)  # Optimistic Concurrency Control!


class ProductOut(BaseModel):
    id: str
    vendor_id: str
    name: str
    slug: str
    category: str
    description: str
    price_cents: int
    flash_price_cents: int | None
    is_flash_sale: bool
    stock: int
    version: int
    image_url: str | None
    avg_rating: float
    review_count: int

    model_config = {"from_attributes": True}


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(min_length=2, max_length=1000)


class ReviewOut(BaseModel):
    id: str
    product_id: str
    author_name: str
    rating: int
    comment: str
    created_at: datetime

    model_config = {"from_attributes": True}


def _slugify(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", val.lower()).strip("-") or "item"


@router.get("", response_model=list[ProductOut])
async def list_products(
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    flash_only: bool = Query(default=False),
    sort: str = Query(default="newest"),  # newest | price_asc | price_desc | rating
    db: AsyncSession = Depends(get_db),
) -> list[ProductOut]:
    stmt = select(Product)
    if q:
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(Product.name.ilike(pat), Product.description.ilike(pat)))
    if category:
        stmt = stmt.where(Product.category == category)
    if flash_only:
        stmt = stmt.where(Product.is_flash_sale.is_(True))

    if sort == "price_asc":
        stmt = stmt.order_by(asc(Product.price_cents))
    elif sort == "price_desc":
        stmt = stmt.order_by(desc(Product.price_cents))
    elif sort == "rating":
        stmt = stmt.order_by(desc(Product.avg_rating))
    else:
        stmt = stmt.order_by(desc(Product.is_flash_sale), desc(Product.created_at))

    rows = (await db.execute(stmt)).scalars().all()
    return [ProductOut.model_validate(p) for p in rows]


@router.get("/{product_id}", response_model=ProductOut)
async def get_product(product_id: str, db: AsyncSession = Depends(get_db)) -> ProductOut:
    p = await db.get(Product, product_id)
    if not p:
        raise AppException(404, "Product Not Found", "Product does not exist.")
    return ProductOut.model_validate(p)


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate,
    vendor: User = Depends(require_roles(UserRole.VENDOR, UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> ProductOut:
    base_slug = _slugify(payload.name)
    slug = base_slug
    idx = 1
    while (await db.execute(select(Product).where(Product.slug == slug))).scalar_one_or_none():
        idx += 1
        slug = f"{base_slug}-{idx}"

    product = Product(vendor_id=vendor.id, slug=slug, **payload.model_dump())
    db.add(product)
    await db.flush()
    if product.is_flash_sale:
        await redis_manager.flash_seed_stock(product.id, product.stock)
    return ProductOut.model_validate(product)


@router.patch("/{product_id}", response_model=ProductOut)
async def update_product_optimistic(
    product_id: str,
    payload: ProductUpdate,
    vendor: User = Depends(require_roles(UserRole.VENDOR, UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> ProductOut:
    """
    Optimistic Locking: rejects stale concurrent updates with HTTP 409 Conflict
    if `expected_version` doesn't match the current `product.version`!
    """
    product = await db.get(Product, product_id)
    if not product:
        raise AppException(404, "Product Not Found", "Product does not exist.")
    if product.vendor_id != vendor.id and vendor.role != UserRole.ADMIN:
        raise AppException(403, "Forbidden", "You can only edit your own products.")
    if product.version != payload.expected_version:
        raise AppException(
            status.HTTP_409_CONFLICT,
            "Optimistic Lock Conflict",
            f"Product was modified concurrently (expected v{payload.expected_version}, found v{product.version}). Refresh and retry.",
        )

    updates = payload.model_dump(exclude={"expected_version"}, exclude_unset=True)
    for k, v in updates.items():
        setattr(product, k, v)
    product.version += 1
    await db.flush()
    if product.is_flash_sale:
        await redis_manager.flash_seed_stock(product.id, product.stock)
    return ProductOut.model_validate(product)


@router.get("/{product_id}/reviews", response_model=list[ReviewOut])
async def list_reviews(product_id: str, db: AsyncSession = Depends(get_db)) -> list[ReviewOut]:
    rows = (
        (
            await db.execute(
                select(Review)
                .where(Review.product_id == product_id)
                .order_by(desc(Review.created_at))
            )
        )
        .scalars()
        .all()
    )
    return [ReviewOut.model_validate(r) for r in rows]


@router.post("/{product_id}/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
async def create_review(
    product_id: str,
    payload: ReviewCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReviewOut:
    product = await db.get(Product, product_id)
    if not product:
        raise AppException(404, "Product Not Found", "Product does not exist.")

    review = Review(
        product_id=product_id,
        user_id=user.id,
        author_name=user.full_name,
        rating=payload.rating,
        comment=payload.comment.strip(),
    )
    db.add(review)
    # Denormalized rating update
    total_score = product.avg_rating * product.review_count + payload.rating
    product.review_count += 1
    product.avg_rating = round(total_score / product.review_count, 2)
    await db.flush()
    return ReviewOut.model_validate(review)
