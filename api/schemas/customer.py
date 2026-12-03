from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    phone: Optional[str] = Field(None, min_length=7, max_length=30)
    email: Optional[str] = Field(None, max_length=150, pattern=EMAIL_PATTERN)
    address: Optional[str] = Field(None, max_length=255)


class CustomerUpdate(BaseModel):
    # Fields typed without Optional can be left out, but can't be set to null (their columns can't be empty).
    name: str = Field(None, min_length=1, max_length=120)
    phone: Optional[str] = Field(None, min_length=7, max_length=30)
    email: Optional[str] = Field(None, max_length=150, pattern=EMAIL_PATTERN)
    address: Optional[str] = Field(None, max_length=255)


# Response model: no input limits here, so customers saved by guest checkout always display.
class Customer(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    created_at: Optional[datetime] = None
