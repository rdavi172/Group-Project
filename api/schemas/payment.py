from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator

PaymentType = Literal["Credit Card", "Debit Card", "Cash"]
TransactionStatus = Literal["Pending", "Approved", "Declined", "Refunded"]


class PaymentCreate(BaseModel):
    order_id: int
    payment_type: PaymentType
    card_last_four: Optional[str] = Field(None, pattern=r"^\d{4}$")

    @model_validator(mode="after")
    def card_details_match_type(self):
        if self.payment_type == "Cash" and self.card_last_four:
            raise ValueError("Cash payments don't take card details.")
        if self.payment_type != "Cash" and not self.card_last_four:
            raise ValueError("Card payments need the last four digits of the card.")
        return self


class PaymentUpdate(BaseModel):
    # Fields typed without Optional can be left out, but can't be set to null (their columns can't be empty).
    transaction_status: TransactionStatus = None
    payment_type: PaymentType = None
    card_last_four: Optional[str] = Field(None, pattern=r"^\d{4}$")

    @model_validator(mode="after")
    def card_details_match_type(self):
        if self.payment_type == "Cash" and self.card_last_four:
            raise ValueError("Cash payments don't take card details.")
        if self.payment_type in ("Credit Card", "Debit Card") and not self.card_last_four:
            raise ValueError("Switching to a card payment needs the last four digits of the card.")
        return self


class Payment(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    payment_type: str
    card_information: Optional[str] = None
    amount: float
    transaction_status: str
    payment_date: Optional[datetime] = None
