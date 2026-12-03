from sqlalchemy.orm import Session
from fastapi import HTTPException, status, Response
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from ..models import resources as model


def _find(db: Session, resource_id: int):
    resource = db.query(model.Resource).filter(model.Resource.id == resource_id).first()
    if not resource:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingredient not found.")
    return resource


def create(db: Session, request):
    try:
        new_resource = model.Resource(**request.model_dump())
        db.add(new_resource)
        db.commit()
        db.refresh(new_resource)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail=f"An ingredient named '{request.ingredient}' already exists.")
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))
    return new_resource


def read_all(db: Session, low_stock_below: int = None):
    """Every ingredient; with low_stock_below, only the ones running low (for restocking)."""
    try:
        query = db.query(model.Resource)
        if low_stock_below is not None:
            query = query.filter(model.Resource.amount < low_stock_below)
        return query.order_by(model.Resource.ingredient).all()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))


def read_one(db: Session, resource_id: int):
    try:
        return _find(db, resource_id)
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))


def update(db: Session, resource_id: int, request):
    try:
        resource = _find(db, resource_id)
        for field, value in request.model_dump(exclude_unset=True).items():
            setattr(resource, field, value)
        db.commit()
        db.refresh(resource)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="An ingredient with that name already exists.")
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))
    return resource


def delete(db: Session, resource_id: int):
    try:
        resource = _find(db, resource_id)
        if resource.recipes:
            used_in = ", ".join(sorted({r.sandwich.sandwich_name for r in resource.recipes if r.sandwich}))
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"'{resource.ingredient}' is used in recipes for: {used_in}. "
                       f"Remove it from those recipes first.",
            )
        db.delete(resource)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="This ingredient is used in recipes, so it can't be deleted.")
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
