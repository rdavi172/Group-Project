from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class SandwichBase(BaseModel):
    sandwich_name: str
    price: float
    food_category: Optional[str] = None


class SandwichCreate(SandwichBase):
    sandwich_name: str = Field(..., min_length=1, max_length=100)
    price: float = Field(..., gt=0, le=99.99)
    food_category: Optional[str] = Field(None, max_length=50)


class SandwichUpdate(BaseModel):
    sandwich_name: Optional[str] = Field(None, min_length=1, max_length=100)
    price: Optional[float] = Field(None, gt=0, le=99.99)
    food_category: Optional[str] = Field(None, max_length=50)


class Sandwich(SandwichBase):
    id: int

    class ConfigDict:
        from_attributes = True