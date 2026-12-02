from datetime import date, datetime, timezone
from typing import List
from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import promotion as promo_model
from ..models.orders import Order
from ..models.reviews import Review
from ..models.sandwiches import Sandwich
from ..schemas.customer_features import (
    ApplyPromoResponse,
    DishReviewsListResponse,
    ReviewCreate,
    ReviewResponse,
    ReviewUpdate,
)


def _get_promotion_model():
    for name in ("Promotion", "Promotions"):
        if hasattr(promo_model, name):
            return getattr(promo_model, name)
    raise AttributeError("Could not find Promotion or Promotions model in ..models.promotions")


# =====================================================================
# PRESENTATION SECTION [AJ - Customer Function 1]: Rate & Review Dishes
# Talking point: Lets customers submit 1-5 star ratings and comments on
# sandwiches, view all reviews & average rating, and perform full CRUD.
# =====================================================================
def create_review(db: Session, payload: ReviewCreate) -> ReviewResponse:
    sandwich = db.query(Sandwich).filter(Sandwich.id == payload.sandwich_id).first()
    if not sandwich:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sandwich with id {payload.sandwich_id} not found.",
        )

    if payload.order_id is not None:
        order = db.query(Order).filter(Order.id == payload.order_id).first()
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Order with id {payload.order_id} not found.",
            )

    review = Review(
        sandwich_id=payload.sandwich_id,
        order_id=payload.order_id,
        customer_name=payload.customer_name.strip() or "Guest",
        rating=payload.rating,
        comment=payload.comment.strip() if payload.comment else None,
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return ReviewResponse.model_validate(review)


def list_reviews_for_sandwich(db: Session, sandwich_id: int) -> DishReviewsListResponse:
    sandwich = db.query(Sandwich).filter(Sandwich.id == sandwich_id).first()
    if not sandwich:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sandwich with id {sandwich_id} not found.",
        )

    reviews: List[Review] = (
        db.query(Review)
        .filter(Review.sandwich_id == sandwich_id)
        .order_by(Review.created_at.desc())
        .all()
    )

    count = len(reviews)
    avg_rating = round(sum(r.rating for r in reviews) / count, 2) if count > 0 else 0.0

    return DishReviewsListResponse(
        sandwich_id=sandwich_id,
        sandwich_name=sandwich.sandwich_name,
        average_rating=avg_rating,
        review_count=count,
        reviews=[ReviewResponse.model_validate(r) for r in reviews],
    )


def get_review_by_id(db: Session, review_id: int) -> ReviewResponse:
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")
    return ReviewResponse.model_validate(review)


def update_review(db: Session, review_id: int, payload: ReviewUpdate) -> ReviewResponse:
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")

    if payload.rating is not None:
        review.rating = payload.rating
    if payload.comment is not None:
        review.comment = payload.comment.strip() if payload.comment.strip() else None
    if payload.customer_name is not None and payload.customer_name.strip():
        review.customer_name = payload.customer_name.strip()

    db.commit()
    db.refresh(review)
    return ReviewResponse.model_validate(review)


def delete_review(db: Session, review_id: int) -> dict:
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")

    db.delete(review)
    db.commit()
    return {"deleted": True, "id": review_id}


# =====================================================================
# PRESENTATION SECTION [AJ - Customer Function 2]: Promo Validation
# Talking point: Checks expiration date and active flag so expired or
# inactive promotional codes are rejected cleanly with HTTP 400.
# =====================================================================
def _validate_promo_not_expired(promo) -> None:
    today = date.today()
    now_utc = datetime.now(timezone.utc)

    for attr in ("expiration_date", "expires_at", "valid_until", "expiry_date"):
        exp = getattr(promo, attr, None)
        if exp is None:
            continue
        if isinstance(exp, datetime):
            if exp.replace(tzinfo=None) < now_utc.replace(tzinfo=None):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Promotional code has expired.",
                )
            return
        if isinstance(exp, date):
            if exp < today:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Promotional code has expired.",
                )
            return

    for active_attr in ("is_active", "active"):
        if hasattr(promo, active_attr) and getattr(promo, active_attr) is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Promotional code is inactive.",
            )


# =====================================================================
# PRESENTATION SECTION [AJ - Customer Function 2]: Apply Promo Code
# Talking point: Looks up the promo case-insensitively, calculates
# percentage or flat discount, links promo_id on Order, and updates price.
# =====================================================================
def apply_promo_to_order(db: Session, order_id: int, code: str) -> ApplyPromoResponse:
    PromotionModel = _get_promotion_model()

    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order with id {order_id} not found.",
        )

    normalized_code = code.strip().upper()
    code_col = None
    for attr in ("code", "promo_code", "name"):
        if hasattr(PromotionModel, attr):
            code_col = getattr(PromotionModel, attr)
            break
    if code_col is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Promotion model missing code column.",
        )

    promo = db.query(PromotionModel).filter(func.upper(code_col) == normalized_code).first()
    if not promo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Promotional code '{normalized_code}' was not found.",
        )

    _validate_promo_not_expired(promo)

    original_total = round(float(order.total_price or 0.0), 2)
    if original_total <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot apply promotional code to an order with zero or negative total.",
        )

    pct_val = (
        getattr(promo, "discount_percent", None)
        or getattr(promo, "percentage", None)
        or getattr(promo, "percent_off", None)
    )
    flat_val = (
        getattr(promo, "discount_amount", None)
        or getattr(promo, "amount_off", None)
        or getattr(promo, "discount_value", None)
        or getattr(promo, "discount", None)
    )

    if pct_val is not None and float(pct_val) > 0:
        discount_type = "percentage"
        discount_value = float(pct_val)
        discount_amount = round(original_total * (discount_value / 100.0), 2)
    elif flat_val is not None and float(flat_val) > 0:
        discount_type = "flat"
        discount_value = float(flat_val)
        discount_amount = round(min(original_total, discount_value), 2)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Promotional code does not have a valid discount value configured.",
        )

    final_total = round(max(0.0, original_total - discount_amount), 2)
    order.total_price = final_total
    order.promo_id = promo.id

    db.commit()
    db.refresh(order)

    return ApplyPromoResponse(
        order_id=order_id,
        promo_id=promo.id,
        promo_code=normalized_code,
        discount_type=discount_type,
        discount_value=discount_value,
        original_total=original_total,
        discount_amount=discount_amount,
        final_total=final_total,
        message=f"Applied {normalized_code} for ${discount_amount:.2f} off.",
    )