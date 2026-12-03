from datetime import date
from typing import Literal, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..controllers.order_reports_controller import (
    get_daily_revenue,
    get_orders_by_type,
    get_orders_in_date_range,
)
from ..dependencies.database import get_db
from ..schemas.order_reports import DailyRevenueResponse, DateRangeOrdersResponse, OrdersByTypeResponse

# =====================================================================
# PRESENTATION SECTION [AJ - Staff Reporting Router]: Endpoints
# Talking point: Exposes GET /orders/revenue/daily and GET /orders/range
# with query parameter validation for restaurant staff.
# =====================================================================
router = APIRouter(
    prefix="/orders",
    tags=["Orders - Staff Reporting (AJ)"],
)


@router.get(
    "/revenue/daily",
    response_model=DailyRevenueResponse,
    summary="Get total food sales revenue for a given day",
)
def daily_revenue_endpoint(
    target_date: Optional[date] = Query(
        default=None,
        alias="date",
        description="Date in YYYY-MM-DD format; defaults to today if omitted.",
    ),
    db: Session = Depends(get_db),
) -> DailyRevenueResponse:
    return get_daily_revenue(db=db, target_date=target_date)


@router.get(
    "/range",
    response_model=DateRangeOrdersResponse,
    summary="List orders within a specific date range",
)
def orders_by_date_range_endpoint(
    start_date: date = Query(..., description="Start date in YYYY-MM-DD format (inclusive)."),
    end_date: date = Query(..., description="End date in YYYY-MM-DD format (inclusive)."),
    db: Session = Depends(get_db),
) -> DateRangeOrdersResponse:
    return get_orders_in_date_range(db=db, start_date=start_date, end_date=end_date)


@router.get(
    "/by-type",
    response_model=OrdersByTypeResponse,
    summary="List orders by dine_in, takeout, or delivery",
)
def orders_by_type_endpoint(
    order_type: Optional[Literal["dine_in", "takeout", "delivery"]] = Query(
        default=None, description="Leave empty for all orders"
    ),
    db: Session = Depends(get_db),
) -> OrdersByTypeResponse:
    return get_orders_by_type(db=db, order_type=order_type)
