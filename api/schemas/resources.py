from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class ResourceCreate(BaseModel):
    ingredient: str = Field(..., min_length=1, max_length=100)
    amount: int = Field(0, ge=0, description="How much is in stock")
    unit: str = Field(..., min_length=1, max_length=100, description="e.g. slices, oz, leaves")


class ResourceUpdate(BaseModel):
    # Fields typed without Optional can be left out, but can't be set to null (their columns can't be empty).
    ingredient: str = Field(None, min_length=1, max_length=100)
    amount: int = Field(None, ge=0, description="Set the new stock level, e.g. after restocking")
    unit: str = Field(None, min_length=1, max_length=100)


class Resource(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ingredient: str
    amount: int
    unit: str
