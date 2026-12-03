from datetime import datetime, timedelta, timezone
from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator


def _ten_days_from_now() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=10)


def _must_be_after_today(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    expires = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if expires.date() <= datetime.now(timezone.utc).date():
        raise ValueError("Expiration date must be after today.")
    return expires


class PromotionCreate(BaseModel):
    code: str = Field(..., min_length=3, max_length=20, examples=["SAVE20"])
    description: Optional[str] = Field(None, max_length=255)
    discount_percent: Optional[float] = Field(None, gt=0, le=100, description="e.g. 20 for 20% off")
    discount_amount: Optional[float] = Field(None, gt=0, description="e.g. 5 for $5.00 off")
    expiration_date: datetime = Field(default_factory=_ten_days_from_now,
                                      description="Defaults to 10 days from now; must be after today")
    is_active: bool = True

    @field_validator("expiration_date")
    @classmethod
    def expiration_after_today(cls, value):
        return _must_be_after_today(value)

    @model_validator(mode="after")
    def one_kind_of_discount(self):
        if (self.discount_percent is None) == (self.discount_amount is None):
            raise ValueError("Give either discount_percent or discount_amount, not both.")
        self.code = self.code.strip().upper()
        return self


class PromotionUpdate(BaseModel):
    description: Optional[str] = Field(None, max_length=255)
    discount_percent: Optional[float] = Field(None, gt=0, le=100)
    discount_amount: Optional[float] = Field(None, gt=0)
    expiration_date: Optional[datetime] = None
    is_active: Optional[bool] = None

    @field_validator("expiration_date")
    @classmethod
    def expiration_after_today(cls, value):
        return _must_be_after_today(value)

    @model_validator(mode="after")
    def one_kind_of_discount(self):
        if self.discount_percent is not None and self.discount_amount is not None:
            raise ValueError("Give either discount_percent or discount_amount, not both.")
        return self


class PromotionResponse(BaseModel):
    id: int
    code: str
    description: Optional[str] = None
    discount_percent: Optional[float] = None
    discount_amount: Optional[float] = None
    expiration_date: Optional[datetime] = None
    is_active: bool
    is_expired: bool
    remaining_days: float
    times_used: int
    created_at: Optional[datetime] = None
