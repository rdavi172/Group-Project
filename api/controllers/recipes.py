from sqlalchemy.orm import Session
from fastapi import HTTPException, status, Response
from sqlalchemy.exc import SQLAlchemyError
from ..models import recipes as model
from ..models import resources as resource_model
from ..models import sandwiches as sandwich_model


def _find(db: Session, recipe_id: int):
    recipe = db.query(model.Recipe).filter(model.Recipe.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found.")
    return recipe


def _check_links(db: Session, sandwich_id: int, resource_id: int, recipe_id: int = None):
    """The sandwich and the ingredient must exist, and a sandwich lists each ingredient only once."""
    if not db.query(sandwich_model.Sandwich).filter(sandwich_model.Sandwich.id == sandwich_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Sandwich {sandwich_id} not found.")
    if not db.query(resource_model.Resource).filter(resource_model.Resource.id == resource_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Ingredient {resource_id} not found.")
    duplicate = db.query(model.Recipe).filter(model.Recipe.sandwich_id == sandwich_id,
                                              model.Recipe.resource_id == resource_id)
    if recipe_id is not None:
        duplicate = duplicate.filter(model.Recipe.id != recipe_id)
    if duplicate.first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Sandwich {sandwich_id} already uses ingredient {resource_id}. Update that recipe's amount instead.",
        )


def create(db: Session, request):
    try:
        _check_links(db, request.sandwich_id, request.resource_id)
        new_recipe = model.Recipe(**request.model_dump())
        db.add(new_recipe)
        db.commit()
        db.refresh(new_recipe)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))
    return new_recipe


def read_all(db: Session, sandwich_id: int = None):
    try:
        query = db.query(model.Recipe)
        if sandwich_id is not None:
            query = query.filter(model.Recipe.sandwich_id == sandwich_id)
        return query.order_by(model.Recipe.id).all()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))


def read_one(db: Session, recipe_id: int):
    try:
        return _find(db, recipe_id)
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))


def update(db: Session, recipe_id: int, request):
    try:
        recipe = _find(db, recipe_id)
        changes = request.model_dump(exclude_unset=True)
        if "sandwich_id" in changes or "resource_id" in changes:
            _check_links(db, changes.get("sandwich_id", recipe.sandwich_id),
                         changes.get("resource_id", recipe.resource_id), recipe_id=recipe_id)
        for field, value in changes.items():
            setattr(recipe, field, value)
        db.commit()
        db.refresh(recipe)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))
    return recipe


def delete(db: Session, recipe_id: int):
    try:
        recipe = _find(db, recipe_id)
        db.delete(recipe)
        db.commit()
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
