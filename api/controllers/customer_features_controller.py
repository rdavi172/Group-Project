import re
from collections import Counter
from datetime import date, datetime, timezone
from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import promotion as promo_model
from ..models.order_details import OrderDetail
from ..models.orders import Order
from ..models.reviews import Review
from ..models.sandwiches import Sandwich
from ..schemas.customer_features import (
    ApplyPromoResponse,
    CustomerComplaint,
    DissatisfactionReportResponse,
    DishReviewsListResponse,
    FlaggedDish,
    ReviewCreate,
    ReviewResponse,
    ReviewUpdate,
    StaffReviewItem,
    StaffReviewsResponse,
)

COMPLAINT_KEYWORDS = {
    "cold", "salty", "bland", "small", "late",
    "burnt", "raw", "warm", "expensive", "soggy", "slow", "dry",
}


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
        lines = getattr(order, "order_details", None)
        if lines is not None and not any(
            getattr(line, "menu_item_id", None) == payload.sandwich_id for line in lines
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Sandwich {payload.sandwich_id} is not part of order {payload.order_id}.",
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


def _complaint_reasons(comment: Optional[str]) -> List[str]:
    if not comment:
        return []
    words = set(re.findall(r"\b\w+\b", comment.lower()))
    return sorted(words & COMPLAINT_KEYWORDS)



def list_reviews(db: Session, sandwich_id: Optional[int] = None, complaints_only: bool = False) -> StaffReviewsResponse:
    query = db.query(Review)
    if sandwich_id is not None:
        query = query.filter(Review.sandwich_id == sandwich_id)
    if complaints_only:
        query = query.filter(Review.rating <= 3)
    reviews = query.order_by(Review.created_at.desc(), Review.id.desc()).all()

    items = []
    for review in reviews:
        unhappy = review.rating <= 3
        items.append(StaffReviewItem(
            review_id=review.id,
            sandwich_id=review.sandwich_id,
            sandwich_name=review.sandwich.sandwich_name if review.sandwich else None,
            order_id=review.order_id,
            customer_name=review.customer_name,
            rating=review.rating,
            status="Dissatisfied" if unhappy else "Satisfied",
            comment=review.comment,
            dissatisfaction_reasons=_complaint_reasons(review.comment) if unhappy else [],
            created_at=review.created_at,
        ))
    return StaffReviewsResponse(total_reviews=len(items), reviews=items)



def dissatisfaction_report(db: Session, max_rating: float = 3.0, max_orders: int = 20) -> DissatisfactionReportResponse:
    ordered = dict(
        db.query(OrderDetail.menu_item_id, func.coalesce(func.sum(OrderDetail.amount), 0))
        .join(Order, OrderDetail.order_id == Order.id)
        .filter(func.lower(Order.order_status) != "cancelled")
        .group_by(OrderDetail.menu_item_id)
        .all()
    )

    overall_reasons = Counter()
    flagged = []
    for dish in db.query(Sandwich).order_by(Sandwich.id).all():
        reviews = db.query(Review).filter(Review.sandwich_id == dish.id).all()
        average = round(sum(r.rating for r in reviews) / len(reviews), 2) if reviews else None
        complaints = [r for r in reviews if r.rating <= 3]

        reasons = Counter()
        for review in complaints:
            found = _complaint_reasons(review.comment)
            reasons.update(found)
            overall_reasons.update(found)

        order_count = int(ordered.get(dish.id, 0))
        less_popular = order_count <= max_orders
        has_complaints = (average is not None and average <= max_rating) or len(complaints) > 0
        if less_popular or has_complaints:
            flagged.append(FlaggedDish(
                sandwich_id=dish.id,
                sandwich_name=dish.sandwich_name,
                order_count=order_count,
                average_rating=average,
                total_reviews=len(reviews),
                complaint_count=len(complaints),
                less_popular=less_popular,
                has_customer_complaints=has_complaints,
                dissatisfaction_reasons=dict(reasons.most_common()),
                customer_complaints=[CustomerComplaint(review_id=r.id, rating=r.rating, comment=r.comment)
                                     for r in complaints],
            ))

    flagged.sort(key=lambda d: (d.order_count, d.average_rating if d.average_rating is not None else 6))
    return DissatisfactionReportResponse(
        overall_dissatisfaction_reasons=dict(overall_reasons.most_common()),
        flagged_dishes=flagged,
    )


# =====================================================================
# PRESENTATION SECTION [AJ - Customer Function 2]: Promo Validation
# Talking point: Checks expiration date and active flag so expired or
# inactive promotional codes are rejected cleanly with HTTP 400.
# =====================================================================
def _validate_promo_not_expired(promo) -> None:
    today = date.today()
    now_utc = datetime.now(timezone.utc)

    for active_attr in ("is_active", "active"):
        value = getattr(promo, active_attr, None)
        if value is not None and not value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Promotional code is inactive.",
            )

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


# =====================================================================
# PRESENTATION SECTION [AJ - Customer Function 2]: Apply Promo Code
# Talking point: Looks up the promo case-insensitively, calculates
# percentage or flat discount, links promo_id on Order, and updates price.
# =====================================================================
def find_valid_promo(db: Session, code: str):
    """Find a promo code (case-insensitive) and make sure it is active and not expired."""
    PromotionModel = _get_promotion_model()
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
    return promo, normalized_code


def compute_discount(promo, original_total: float) -> tuple[str, float, float]:
    """Return (discount_type, discount_value, discount_amount) for this promo on this total."""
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
        discount_value = float(pct_val)
        return "percentage", discount_value, round(original_total * (discount_value / 100.0), 2)
    if flat_val is not None and float(flat_val) > 0:
        discount_value = float(flat_val)
        return "flat", discount_value, round(min(original_total, discount_value), 2)
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Promotional code does not have a valid discount value configured.",
    )


def apply_promo_to_order(db: Session, order_id: int, code: str) -> ApplyPromoResponse:
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order with id {order_id} not found.",
        )

    promo, normalized_code = find_valid_promo(db, code)

    if order.promo_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A promotional code has already been applied to this order.",
        )
    if getattr(order, "payment", None) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This order has already been paid. Apply promotional codes before paying.",
        )

    original_total = round(float(order.total_price or 0.0), 2)
    if original_total <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot apply promotional code to an order with zero or negative total.",
        )

    discount_type, discount_value, discount_amount = compute_discount(promo, original_total)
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
