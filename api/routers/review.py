from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ..controllers.customer_features_controller import (
    create_review,
    delete_review,
    get_review_by_id,
    list_reviews_for_sandwich,
    update_review,
)
from ..dependencies.database import get_db
from ..schemas.customer_features import (
    DishReviewsListResponse,
    ReviewCreate,
    ReviewResponse,
    ReviewUpdate,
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