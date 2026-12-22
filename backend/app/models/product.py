from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin


class Product(UUIDMixin, TimestampMixin, Base):
    """
    Multi-vendor Product with:
    - Optimistic Locking (`version` column)
    - Flash-Sale pricing & stock
    - Denormalized `avg_rating` and `review_count` for instant catalog reads
    """

    __tablename__ = "products"
    __table_args__ = (
        Index("ix_products_category_price", "category", "price_cents"),
        Index("ix_products_flash_sale", "is_flash_sale"),
    )

    vendor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    slug: Mapped[str] = mapped_column(String(180), unique=True, index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    flash_price_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_flash_sale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    stock: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)  # Optimistic Lock!
    image_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    avg_rating: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    review_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    reviews = relationship("Review", back_populates="product", cascade="all, delete-orphan")


class Review(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "reviews"

    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    author_name: Mapped[str] = mapped_column(String(120), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False)

    product = relationship("Product", back_populates="reviews")


class Coupon(UUIDMixin, TimestampMixin, Base):
    """Strategy-Pattern Coupon (`percentage` or `fixed_cents`) with min-order & max-uses."""

    __tablename__ = "coupons"

    code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    discount_type: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # percentage | fixed_cents
    discount_value: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    min_order_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_uses: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)
    used_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
