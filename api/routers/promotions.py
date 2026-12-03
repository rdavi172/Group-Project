from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from ..controllers import promotions as controller
from ..schemas import promotions as schema
from ..dependencies.database import get_db

router = APIRouter(
    tags=["Promotions - Staff"],
    prefix="/promotions"
)


@router.post("/", response_model=schema.PromotionResponse, status_code=status.HTTP_201_CREATED)
def create(request: schema.PromotionCreate, db: Session = Depends(get_db)):
    return controller.create(db=db, request=request)


@router.get("/", response_model=list[schema.PromotionResponse])
def read_all(db: Session = Depends(get_db)):
    return controller.read_all(db)


@router.get("/{code}", response_model=schema.PromotionResponse)
def read_one(code: str, db: Session = Depends(get_db)):
    return controller.read_one(db, code=code)


@router.patch("/{code}", response_model=schema.PromotionResponse)
def update(code: str, request: schema.PromotionUpdate, db: Session = Depends(get_db)):
    return controller.update(db=db, code=code, request=request)


@router.delete("/{code}")
def delete(code: str, db: Session = Depends(get_db)):
    return controller.delete(db=db, code=code)
