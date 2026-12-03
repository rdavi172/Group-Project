from datetime import date, datetime, time
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models.orders import Order
from ..models.order_details import OrderDetail
from ..models.sandwiches import Sandwich
from ..schemas.order_reports import (
    DailyRevenueResponse,
    DateRangeOrdersResponse,
    OrdersByTypeResponse,
    OrderSummaryItem,
)

ORDER_TYPES = ("dine_in", "takeout", "delivery")


# =====================================================================
# PRESENTATION SECTION [AJ - Staff Reporting]: Date & Revenue Helpers
# Talking point: Converts a calendar date into full-day start/end bounds
# and reads total_price (or falls back to OrderDetail subtotals).
# =====================================================================
def _day_bounds(target_day: date) -> tuple[datetime, datetime]:
    start_dt = datetime.combine(target_day, time.min)
    end_dt = datetime.combine(target_day, time.max)
    return start_dt, end_dt


def _extract_order_total(order: Order) -> float:
    if getattr(order, "total_price", None) is not None:
        return round(float(order.total_price), 2)

    details = getattr(order, "order_details", None) or []
    subtotal = 0.0
    for item in details:
        if getattr(item, "subtotal", None) is not None:
            subtotal += float(item.subtotal)
        else:
            qty = getattr(item, "amount", 1) or 1
            price = getattr(getattr(item, "menu_item", None), "price", 0.0)
            subtotal += float(price or 0.0) * int(qty)
    return round(subtotal, 2)


def _to_order_summary(order: Order) -> OrderSummaryItem:
    order_dt = None
    if isinstance(order.order_date, datetime):
        order_dt = order.order_date
    elif isinstance(order.order_date, date):
        order_dt = datetime.combine(order.order_date, time.min)

    return OrderSummaryItem(
        id=order.id,
        customer_id=order.customer_id,
        promo_id=order.promo_id,
        order_date=order_dt,
        tracking_number=order.tracking_number,
        order_status=order.order_status,
        total_price=_extract_order_total(order),
        order_type=order.order_type,
        table_number=getattr(order, "table_number", None),
        preferred_pickup_time=getattr(order, "preferred_pickup_time", None),
        delivery_address=getattr(order, "delivery_address", None),
    )


# =====================================================================
# PRESENTATION SECTION [AJ - Staff Function 1]: Daily Food Sales Revenue
# Talking point: Filters orders on a given date, excludes cancelled
# orders, counts orders, and sums total_price for staff accounting.
# =====================================================================
def get_daily_revenue(db: Session, target_date: Optional[date] = None) -> DailyRevenueResponse:
    query_date = target_date or date.today()
    start_dt, end_dt = _day_bounds(query_date)

    orders = (
        db.query(Order)
        .filter(
            Order.order_date >= start_dt,
            Order.order_date <= end_dt,
            func.lower(Order.order_status) != "cancelled",
        )
        .all()
    )

    total_revenue = round(sum(_extract_order_total(order) for order in orders), 2)

    paid = [p for p in (getattr(order, "payment", None) for order in orders)
            if p is not None and p.transaction_status == "Approved"]
    paid_total = round(sum(float(p.amount) for p in paid), 2)

    return DailyRevenueResponse(
        report_date=query_date,
        total_price=total_revenue,
        order_count=len(orders),
        paid_total=paid_total,
        paid_order_count=len(paid),
    )


# =====================================================================
# PRESENTATION SECTION [AJ - Staff Function 2]: Orders in Date Range
# Talking point: Validates start_date <= end_date (returning 400 if
# invalid), retrieves matching orders chronologically, and returns totals.
# =====================================================================
def get_orders_in_date_range(
    db: Session,
    start_date: date,
    end_date: date,
) -> DateRangeOrdersResponse:
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="start_date must be on or before end_date.",
        )

    start_dt = datetime.combine(start_date, time.min)
    end_dt = datetime.combine(end_date, time.max)

    orders = (
        db.query(Order)
        .filter(
            Order.order_date >= start_dt,
            Order.order_date <= end_dt,
        )
        .order_by(Order.order_date.asc())
        .all()
    )

    items = [_to_order_summary(order) for order in orders]
    total_amount = round(sum(item.total_price or 0.0 for item in items), 2)

    return DateRangeOrdersResponse(
        start_date=start_date,
        end_date=end_date,
        order_count=len(items),
        total_price=total_amount,
        orders=items,
    )

def get_orders_by_type(db: Session, order_type: Optional[str] = None) -> OrdersByTypeResponse:
    orders = db.query(Order).order_by(Order.order_date.desc(), Order.id.desc()).all()
    summary = {kind: sum(1 for o in orders if o.order_type == kind) for kind in ORDER_TYPES}
    shown = [o for o in orders if order_type is None or o.order_type == order_type]
    return OrdersByTypeResponse(
        order_summary=summary,
        total_orders=len(shown),
        orders=[_to_order_summary(o) for o in shown],
    )
