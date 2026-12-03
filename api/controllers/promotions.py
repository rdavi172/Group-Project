from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from ..models.promotion import Promotion
from ..schemas.promotions import PromotionResponse


def _utc_naive(value):
    """Promo dates are stored as UTC without a time zone, like the rest of the database."""
    if value is None or value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def to_response(promo: Promotion) -> PromotionResponse:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    expires = _utc_naive(promo.expiration_date)
    is_expired = expires is not None and expires < now
    remaining = 0.0 if expires is None or is_expired else round((expires - now).total_seconds() / 86400, 2)
    return PromotionResponse(
        id=promo.id,
        code=promo.code,
        description=promo.description,
        discount_percent=promo.discount_percent,
        discount_amount=promo.discount_amount,
        expiration_date=expires,
        is_active=bool(promo.is_active),
        is_expired=is_expired,
        remaining_days=remaining,
        times_used=len(promo.orders),
        created_at=promo.created_at,
    )


def _find(db: Session, code: str) -> Promotion:
    promo = db.query(Promotion).filter(func.upper(Promotion.code) == code.strip().upper()).first()
    if not promo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Promo code not found.")
    return promo


def create(db: Session, request) -> PromotionResponse:
    if db.query(Promotion).filter(func.upper(Promotion.code) == request.code).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Promo code '{request.code}' already exists.")
    promo = Promotion(
        code=request.code,
        description=request.description,
        discount_percent=request.discount_percent,
        discount_amount=request.discount_amount,
        expiration_date=_utc_naive(request.expiration_date),
        is_active=request.is_active,
    )
    try:
        db.add(promo)
        db.commit()
        db.refresh(promo)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get("orig", e)))
    return to_response(promo)


def read_all(db: Session) -> list[PromotionResponse]:
    return [to_response(p) for p in db.query(Promotion).order_by(Promotion.id).all()]


def read_active(db: Session) -> list[PromotionResponse]:
    """Codes a customer can use right now: active and not expired."""
    return [p for p in read_all(db) if p.is_active and not p.is_expired]


def read_one(db: Session, code: str) -> PromotionResponse:
    return to_response(_find(db, code))


def update(db: Session, code: str, request) -> PromotionResponse:
    promo = _find(db, code)
    changes = request.model_dump(exclude_unset=True)
    # switching between a percent and a flat discount clears the other kind
    if changes.get("discount_percent") is not None:
        promo.discount_amount = None
    if changes.get("discount_amount") is not None:
        promo.discount_percent = None
    for field, value in changes.items():
        if value is None and field in ("discount_percent", "discount_amount", "is_active"):
            continue
        setattr(promo, field, _utc_naive(value) if field == "expiration_date" else value)
    db.commit()
    db.refresh(promo)
    return to_response(promo)


def delete(db: Session, code: str) -> dict:
    promo = _find(db, code)
    if promo.orders:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Promo code '{promo.code}' is used by {len(promo.orders)} order(s). Deactivate it instead (is_active: false).",
        )
    db.delete(promo)
    db.commit()
    return {"message": f"Promo code '{promo.code}' deleted."}
