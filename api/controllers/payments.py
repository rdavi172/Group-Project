from sqlalchemy.orm import Session
from fastapi import HTTPException, status, Response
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


def _find(db: Session, payment_id: int):
    payment = db.query(model.Payment).filter(model.Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found.")
    return payment


def read_all(db: Session, order_id: int = None):
    try:
        query = db.query(model.Payment)
        if order_id is not None:
            query = query.filter(model.Payment.order_id == order_id)
        return query.order_by(model.Payment.id).all()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))


def read_one(db: Session, payment_id: int):
    try:
        return _find(db, payment_id)
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))


def update(db: Session, payment_id: int, request):
    """Staff use: e.g. mark a cash payment Approved once it's collected, or record a refund."""
    try:
        payment = _find(db, payment_id)
        changes = request.model_dump(exclude_unset=True)
        new_type = changes.get("payment_type", payment.payment_type)
        if changes.get("card_last_four") and new_type == "Cash":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Cash payments don't take card details.")
        if "payment_type" in changes:
            payment.payment_type = new_type
            if new_type == "Cash":
                payment.card_information = None
        if changes.get("card_last_four"):
            payment.card_information = f"**** {changes['card_last_four']}"
        if "transaction_status" in changes:
            payment.transaction_status = changes["transaction_status"]
        db.commit()
        db.refresh(payment)
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))
    return payment


def delete(db: Session, payment_id: int):
    """Removes a payment recorded by mistake; the order can then be paid again."""
    try:
        payment = _find(db, payment_id)
        db.delete(payment)
        db.commit()
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e.__dict__.get('orig', e)))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
