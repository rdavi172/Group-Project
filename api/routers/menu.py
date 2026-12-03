from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..controllers import sandwiches as controller
from ..schemas import sandwiches as schema
from ..dependencies.database import get_db

router = APIRouter(tags=["Menu - Customer"])


@router.get("/menu", response_model=schema.MenuResponse)
def view_menu(db: Session = Depends(get_db)):
    return controller.get_menu(db)
