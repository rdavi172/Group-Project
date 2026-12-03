from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from ..controllers import recipes as controller
from ..schemas import recipes as schema
from ..dependencies.database import get_db

router = APIRouter(tags=["Recipes - Staff"], prefix="/recipes")


@router.post("/", response_model=schema.Recipe, status_code=status.HTTP_201_CREATED)
def create(request: schema.RecipeCreate, db: Session = Depends(get_db)):
    return controller.create(db=db, request=request)


@router.get("/", response_model=list[schema.Recipe])
def read_all(sandwich_id: Optional[int] = Query(None, description="Only this sandwich's recipe"),
             db: Session = Depends(get_db)):
    return controller.read_all(db, sandwich_id=sandwich_id)


@router.get("/{recipe_id}", response_model=schema.Recipe)
def read_one(recipe_id: int, db: Session = Depends(get_db)):
    return controller.read_one(db, recipe_id=recipe_id)


@router.put("/{recipe_id}", response_model=schema.Recipe)
def update(recipe_id: int, request: schema.RecipeUpdate, db: Session = Depends(get_db)):
    return controller.update(db=db, recipe_id=recipe_id, request=request)


@router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(recipe_id: int, db: Session = Depends(get_db)):
    return controller.delete(db=db, recipe_id=recipe_id)
