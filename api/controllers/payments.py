from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from ..models import payment as model
from ..models import orders as order_model


def create(db: Session, request):
    try:
        order = db.query(order_model.Order).filter(order_model.Order.id == request.order_id).first()
        if not order:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found!")
        if order.payment:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This order already has a payment.")
        if order.total_price <= 0:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This order has nothing to pay for yet.")

        is_card = request.payment_type != "Cash"
        new_payment = model.Payment(
            order=order,
            payment_type=request.payment_type,
            amount=order.total_price,
            card_information=f"**** {request.card_last_four}" if is_card else None,
            transaction_status="Approved" if is_card else "Pending"
        )

        db.add(new_payment)
        db.commit()
        db.refresh(new_payment)
    except SQLAlchemyError as e:
        db.rollback()
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)

    return new_payment
