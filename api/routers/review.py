from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ..controllers.customer_features_controller import (
    create_review,
    delete_review,
    dissatisfaction_report,
    get_review_by_id,
    list_reviews,
    list_reviews_for_sandwich,
    update_review,
)
from ..dependencies.database import get_db
from ..schemas.customer_features import (
    DishReviewsListResponse,
    DissatisfactionReportResponse,
    ReviewCreate,
    ReviewResponse,
    ReviewUpdate,
    StaffReviewsResponse,
)

# =====================================================================
# PRESENTATION SECTION [AJ - Reviews Router]: Dish Rating & Review CRUD
# Talking point: Supports creating reviews, listing dish reviews with
# average rating, and reading/updating/deleting individual reviews.
# =====================================================================
router = APIRouter(
    prefix="/reviews",
    tags=["Reviews - Customer (AJ)"],
)


@router.post("/", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
def post_review(payload: ReviewCreate, db: Session = Depends(get_db)) -> ReviewResponse:
    return create_review(db=db, payload=payload)


@router.get("/sandwich/{sandwich_id}", response_model=DishReviewsListResponse)
def get_sandwich_reviews(sandwich_id: int, db: Session = Depends(get_db)) -> DishReviewsListResponse:
    return list_reviews_for_sandwich(db=db, sandwich_id=sandwich_id)


@router.get("/{review_id}", response_model=ReviewResponse)
def read_review(review_id: int, db: Session = Depends(get_db)) -> ReviewResponse:
    return get_review_by_id(db=db, review_id=review_id)


@router.patch("/{review_id}", response_model=ReviewResponse)
def patch_review(
    review_id: int,
    payload: ReviewUpdate,
    db: Session = Depends(get_db),
) -> ReviewResponse:
    return update_review(db=db, review_id=review_id, payload=payload)


@router.delete("/{review_id}")
def remove_review(review_id: int, db: Session = Depends(get_db)) -> dict:
    return delete_review(db=db, review_id=review_id)

staff_router = APIRouter(
    prefix="/reviews",
    tags=["Reviews - Staff"],
)


@staff_router.get("/", response_model=StaffReviewsResponse)
def get_all_reviews(
    sandwich_id: Optional[int] = Query(None, description="Only reviews for this sandwich"),
    complaints_only: bool = Query(False, description="Only reviews rated 3 stars or less"),
    db: Session = Depends(get_db),
) -> StaffReviewsResponse:
    return list_reviews(db=db, sandwich_id=sandwich_id, complaints_only=complaints_only)


@staff_router.get("/dissatisfaction", response_model=DissatisfactionReportResponse)
def get_dissatisfaction_report(
    max_rating: float = Query(3.0, ge=1, le=5, description="Flag dishes averaging this rating or lower"),
    max_orders: int = Query(20, ge=0, description="Flag dishes ordered this many times or fewer"),
    db: Session = Depends(get_db),
) -> DissatisfactionReportResponse:
    return dissatisfaction_report(db=db, max_rating=max_rating, max_orders=max_orders)
