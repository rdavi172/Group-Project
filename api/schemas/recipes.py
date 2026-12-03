from typing import Optional
from pydantic import BaseModel, ConfigDict, Field
from .resources import Resource
from .sandwiches import Sandwich


class RecipeCreate(BaseModel):
    sandwich_id: int
    resource_id: int
    amount: int = Field(..., gt=0, description="How much of the ingredient one sandwich uses")


class RecipeUpdate(BaseModel):
    # Fields typed without Optional can be left out, but can't be set to null (their columns can't be empty).
    sandwich_id: int = None
    resource_id: int = None
    amount: int = Field(None, gt=0)


class Recipe(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sandwich_id: Optional[int] = None
    resource_id: Optional[int] = None
    amount: int
    sandwich: Optional[Sandwich] = None
    resource: Optional[Resource] = None
