from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


# =====================================================================
# PRESENTATION SECTION [AJ - Dish Reviews]: Review Request & Response Schemas
# Talking point: Validates ratings strictly between 1 and 5 stars and
# formats average dish ratings alongside individual customer reviews.
# =====================================================================
class ReviewCreate(BaseModel):
    sandwich_id: int = Field(..., gt=0, description="ID of the sandwich being reviewed")
    rating: int = Field(..., ge=1, le=5, description="Star rating from 1 to 5")
    comment: Optional[str] = Field(default=None, max_length=1000)
    customer_name: str = Field(default="Guest", min_length=1, max_length=100)
    order_id: Optional[int] = Field(default=None, gt=0)


class ReviewUpdate(BaseModel):
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=1000)
    customer_name: Optional[str] = Field(default=None, min_length=1, max_length=100)


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sandwich_id: int
    order_id: Optional[int] = None
    customer_name: str
    rating: int
    comment: Optional[str] = None
    created_at: datetime


class DishReviewsListResponse(BaseModel):
    sandwich_id: int
    sandwich_name: Optional[str] = None
    average_rating: float = Field(..., ge=0, le=5)
    review_count: int = Field(..., ge=0)
    reviews: List[ReviewResponse]


# ------------------------------------------------------------------
# PRESENTATION SECTION [AJ - Promo Codes]: Promo Application Schemas
# Talking point: Shows original total, discount amount, and final price
# clearly after applying a valid promotion code to an order.
# ------------------------------------------------------------------
class StaffReviewItem(BaseModel):
    review_id: int
    sandwich_id: int
    sandwich_name: Optional[str] = None
    order_id: Optional[int] = None
    customer_name: str
    rating: int
    status: str = Field(..., description='"Dissatisfied" for ratings of 3 or less, otherwise "Satisfied"')
    comment: Optional[str] = None
    dissatisfaction_reasons: List[str] = Field(default_factory=list)
    created_at: datetime


class StaffReviewsResponse(BaseModel):
    total_reviews: int
    reviews: List[StaffReviewItem]


class CustomerComplaint(BaseModel):
    review_id: int
    rating: int
    comment: Optional[str] = None


class FlaggedDish(BaseModel):
    sandwich_id: int
    sandwich_name: Optional[str] = None
    order_count: int = Field(..., description="How many of this dish have been ordered (cancelled orders excluded)")
    average_rating: Optional[float] = None
    total_reviews: int
    complaint_count: int
    less_popular: bool
    has_customer_complaints: bool
    dissatisfaction_reasons: dict[str, int] = Field(default_factory=dict)
    customer_complaints: List[CustomerComplaint] = Field(default_factory=list)


class DissatisfactionReportResponse(BaseModel):
    overall_dissatisfaction_reasons: dict[str, int]
    flagged_dishes: List[FlaggedDish]


class ApplyPromoRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=50, description="Promotional code to apply")


class ApplyPromoResponse(BaseModel):
    order_id: int
    promo_id: int
    promo_code: str
    discount_type: str
    discount_value: float
    original_total: float
    discount_amount: float
    final_total: float
    message: str