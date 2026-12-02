from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class PaymentCreate(BaseModel):
    order_id: int
    payment_type: Literal["Credit Card", "Debit Card", "Cash"]
    card_last_four: Optional[str] = Field(None, pattern=r"^\d{4}$")

    @model_validator(mode="after")
    def card_details_match_type(self):
        if self.payment_type == "Cash" and self.card_last_four:
            raise ValueError("Cash payments don't take card details.")
        if self.payment_type != "Cash" and not self.card_last_four:
            raise ValueError("Card payments need the last four digits of the card.")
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
