from sqlalchemy.orm import Session
from fastapi import HTTPException, status, Response, Depends
from ..models import order_details as model
from ..models import recipes as recipe_model
from sqlalchemy.exc import SQLAlchemyError


def use_ingredients(db: Session, items):
    """items is a list of (menu_item_id, quantity) pairs.
    Takes every ingredient the whole order needs out of stock,
    or raises a 409 listing what's short (and takes nothing)."""
    needed = {}
    for menu_item_id, quantity in items:
        recipes = db.query(recipe_model.Recipe).filter(
            recipe_model.Recipe.sandwich_id == menu_item_id
        ).all()
        for recipe in recipes:
            needed[recipe.resource] = needed.get(recipe.resource, 0) + recipe.amount * quantity

    shortages = [
        f"{resource.ingredient}: need {amount} {resource.unit}, only {resource.amount} in stock"
        for resource, amount in needed.items()
        if resource.amount < amount
    ]
    if shortages:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": "Not enough ingredients to fulfill this order.", "missing": shortages}
        )

    for resource, amount in needed.items():
        resource.amount -= amount


def create(db: Session, request):
    try:
        use_ingredients(db, [(request.menu_item_id, request.amount)])

        new_item = model.OrderDetail(
            order_id=request.order_id,
            menu_item_id=request.menu_item_id,
            amount=request.amount,
            subtotal=request.subtotal,
            special_instructions=request.special_instructions
        )

        db.add(new_item)
        db.commit()
        db.refresh(new_item)
    except SQLAlchemyError as e:
        db.rollback()
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)

    return new_item


def read_all(db: Session):
    try:
        result = db.query(model.OrderDetail).all()
    except SQLAlchemyError as e:
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return result


def read_one(db: Session, item_id):
    try:
        item = db.query(model.OrderDetail).filter(model.OrderDetail.id == item_id).first()
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
    except SQLAlchemyError as e:
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return item


def update(db: Session, item_id, request):
    try:
        item = db.query(model.OrderDetail).filter(model.OrderDetail.id == item_id)
        if not item.first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
        update_data = request.dict(exclude_unset=True)
        item.update(update_data, synchronize_session=False)
        db.commit()
    except SQLAlchemyError as e:
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return item.first()


def delete(db: Session, item_id):
    try:
        item = db.query(model.OrderDetail).filter(model.OrderDetail.id == item_id)
        if not item.first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
        item.delete(synchronize_session=False)
        db.commit()
    except SQLAlchemyError as e:
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
