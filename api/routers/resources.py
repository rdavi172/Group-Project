from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from ..controllers import resources as controller
from ..schemas import resources as schema
from ..dependencies.database import get_db

router = APIRouter(tags=["Resources (Ingredients) - Staff"], prefix="/resources")


@router.post("/", response_model=schema.Resource, status_code=status.HTTP_201_CREATED)
def create(request: schema.ResourceCreate, db: Session = Depends(get_db)):
    return controller.create(db=db, request=request)


@router.get("/", response_model=list[schema.Resource])
def read_all(low_stock_below: Optional[int] = Query(None, ge=0, description="Only ingredients with less than this in stock"),
             db: Session = Depends(get_db)):
    return controller.read_all(db, low_stock_below=low_stock_below)


@router.get("/{resource_id}", response_model=schema.Resource)
def read_one(resource_id: int, db: Session = Depends(get_db)):
    return controller.read_one(db, resource_id=resource_id)


@router.put("/{resource_id}", response_model=schema.Resource)
def update(resource_id: int, request: schema.ResourceUpdate, db: Session = Depends(get_db)):
    return controller.update(db=db, resource_id=resource_id, request=request)


@router.delete("/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(resource_id: int, db: Session = Depends(get_db)):
    return controller.delete(db=db, resource_id=resource_id)
