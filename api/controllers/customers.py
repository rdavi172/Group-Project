from sqlalchemy.orm import Session
from fastapi import HTTPException, status, Response
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from ..models import customers as model


def _find(db: Session, customer_id: int):
    customer = db.query(model.Customer).filter(model.Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")
    return customer


def create(db: Session, request):
    try:
        new_customer = model.Customer(**request.model_dump())
        db.add(new_customer)
        db.commit()
        db.refresh(new_customer)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))
    return new_customer


def read_all(db: Session, name: str = None):
    try:
        query = db.query(model.Customer)
        if name:
            query = query.filter(model.Customer.name.ilike(f"%{name}%"))
        return query.order_by(model.Customer.id).all()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))


def read_one(db: Session, customer_id: int):
    try:
        return _find(db, customer_id)
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))


def update(db: Session, customer_id: int, request):
    try:
        customer = _find(db, customer_id)
        for field, value in request.model_dump(exclude_unset=True).items():
            setattr(customer, field, value)
        db.commit()
        db.refresh(customer)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))
    return customer


def delete(db: Session, customer_id: int):
    try:
        customer = _find(db, customer_id)
        if customer.orders:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Customer {customer_id} has {len(customer.orders)} order(s), so they can't be deleted.",
            )
        db.delete(customer)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="This customer has orders, so they can't be deleted.")
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
