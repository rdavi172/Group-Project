from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator
from .order_details import OrderDetail
from .payment import Payment

OrderType = Literal["dine_in", "takeout", "delivery"]


class OrderBase(BaseModel):
    customer_id: int
    promo_id: Optional[int] = None
    tracking_number: str
    order_status: str = "Pending"
    total_price: float
    order_type: str
    table_number: Optional[int] = None
    preferred_pickup_time: Optional[str] = None
    delivery_address: Optional[str] = None


class OrderCreate(OrderBase):
    order_type: OrderType
    table_number: Optional[int] = Field(None, ge=1)
    preferred_pickup_time: Optional[str] = Field(None, max_length=50)
    delivery_address: Optional[str] = Field(None, max_length=255)


class OrderUpdate(BaseModel):
    customer_id: Optional[int] = None
    promo_id: Optional[int] = None
    tracking_number: Optional[str] = None
    order_status: Optional[str] = None
    total_price: Optional[float] = None
    order_type: Optional[OrderType] = None
    table_number: Optional[int] = Field(None, ge=1)
    preferred_pickup_time: Optional[str] = Field(None, max_length=50)
    delivery_address: Optional[str] = Field(None, max_length=255)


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
    address: Optional[str] = Field(None, max_length=255, description="Required for delivery")
    order_type: OrderType = Field(..., description="dine_in, takeout, or delivery")
    table_number: Optional[int] = Field(None, ge=1, description="Required for dine_in")
    preferred_pickup_time: Optional[str] = Field(None, max_length=50, description="Optional for takeout, e.g. 6:30 PM")
    promo_code: Optional[str] = Field(None, max_length=50, description="Optional promotional code")
    items: list[CheckoutItem] = Field(..., min_length=1)

    @model_validator(mode="after")
    def details_needed_for_order_type(self):
        if self.order_type == "dine_in" and self.table_number is None:
            raise ValueError("A table_number is required for dine_in orders.")
        if self.order_type == "delivery" and not (self.address and self.address.strip()):
            raise ValueError("An address is required for delivery orders.")
        return self
