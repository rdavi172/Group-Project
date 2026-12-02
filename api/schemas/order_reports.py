from datetime import date as dt_date, datetime
from typing import Any, List, Optional
from pydantic import BaseModel, ConfigDict, Field


# =====================================================================
# PRESENTATION SECTION [AJ - Staff Reporting]: Revenue & Date-Range Schemas
# Talking point: Enforces typed JSON responses for daily revenue totals
# and filtered order lists returned to restaurant staff.
# =====================================================================
class DailyRevenueResponse(BaseModel):
    report_date: dt_date = Field(..., description="Target sales date (YYYY-MM-DD)")
    total_price: float = Field(..., ge=0, description="Total food sales revenue for the day")
    order_count: int = Field(..., ge=0, description="Number of matching orders included")


class OrderSummaryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: Optional[int] = None
    promo_id: Optional[int] = None
    order_date: Optional[datetime] = None
    tracking_number: Optional[str] = None
    order_status: Optional[str] = None
    total_price: Optional[float] = None
    order_type: Optional[str] = None
    extra: dict[str, Any] = Field(default_factory=dict)


class DateRangeOrdersResponse(BaseModel):
    start_date: dt_date
    end_date: dt_date
    order_count: int = Field(..., ge=0)
    total_price: float = Field(..., ge=0)
    orders: List[OrderSummaryItem]