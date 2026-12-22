from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_roles
from app.db.session import get_db
from app.models import Order, OrderItem, OrderStatus, Product, User, UserRole

router = APIRouter(prefix="/vendor", tags=["Vendor Analytics Dashboard"])


class TopProductStat(BaseModel):
    product_id: str | None
    product_name: str
    units_sold: int
    revenue_cents: int


class VendorAnalyticsResponse(BaseModel):
    total_revenue_cents: int
    total_units_sold: int
    total_orders: int
    low_stock_products: list[dict]
    top_products: list[TopProductStat]


@router.get("/analytics", response_model=VendorAnalyticsResponse)
async def vendor_analytics(
    vendor: User = Depends(require_roles(UserRole.VENDOR, UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> VendorAnalyticsResponse:
    """SQL Aggregation Analytics for Vendors (Revenue, Units Sold, Top Products, Low Stock)."""
    agg_stmt = (
        select(
            func.coalesce(func.sum(OrderItem.unit_price_cents * OrderItem.quantity), 0),
            func.coalesce(func.sum(OrderItem.quantity), 0),
            func.count(func.distinct(OrderItem.order_id)),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .where(OrderItem.vendor_id == vendor.id, Order.status == OrderStatus.PAID)
    )
    revenue, units, order_count = (await db.execute(agg_stmt)).one()

    top_stmt = (
        select(
            OrderItem.product_id,
            OrderItem.product_name,
            func.sum(OrderItem.quantity).label("units_sold"),
            func.sum(OrderItem.unit_price_cents * OrderItem.quantity).label("revenue_cents"),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .where(OrderItem.vendor_id == vendor.id, Order.status == OrderStatus.PAID)
        .group_by(OrderItem.product_id, OrderItem.product_name)
        .order_by(desc("revenue_cents"))
        .limit(5)
    )
    top_rows = (await db.execute(top_stmt)).all()

    low_stock_rows = (
        (
            await db.execute(
                select(Product)
                .where(Product.vendor_id == vendor.id, Product.stock <= 15)
                .order_by(Product.stock.asc())
            )
        )
        .scalars()
        .all()
    )

    return VendorAnalyticsResponse(
        total_revenue_cents=int(revenue),
        total_units_sold=int(units),
        total_orders=int(order_count),
        low_stock_products=[{"id": p.id, "name": p.name, "stock": p.stock} for p in low_stock_rows],
        top_products=[
            TopProductStat(
                product_id=r[0],
                product_name=r[1],
                units_sold=int(r[2]),
                revenue_cents=int(r[3]),
            )
            for r in top_rows
        ],
    )
