from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, model_validator
from .order_details import OrderDetail
from .payment import Payment


class OrderBase(BaseModel):
    customer_id: int
    promo_id: Optional[int] = None
    tracking_number: str
    order_status: str = "Pending"
    total_price: float
    order_type: str


class OrderCreate(OrderBase):
    pass


class OrderUpdate(BaseModel):
    customer_id: Optional[int] = None
    promo_id: Optional[int] = None
    tracking_number: Optional[str] = None
    order_status: Optional[str] = None
    total_price: Optional[float] = None
    order_type: Optional[str] = None


class Order(OrderBase):
    id: int
    order_date: Optional[datetime] = None
    order_details: list[OrderDetail] = None
    payment: Optional[Payment] = None

    class ConfigDict:
        from_attributes = True


class CheckoutItem(BaseModel):
    menu_item_id: int
    amount: int = Field(..., gt=0)
    special_instructions: Optional[str] = Field(None, max_length=300)


class GuestCheckout(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    phone_number: str = Field(..., min_length=7, max_length=20)
    email: Optional[str] = Field(None, max_length=255)
    address: Optional[str] = Field(None, max_length=255)
    order_type: str = Field(..., min_length=1, max_length=50)
    items: list[CheckoutItem] = Field(..., min_length=1)

    @model_validator(mode="after")
    def address_needed_for_delivery(self):
        if self.order_type.lower() == "delivery" and not self.address:
            raise ValueError("An address is required for delivery orders.")
        return self
