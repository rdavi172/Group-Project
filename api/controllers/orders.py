import uuid
from decimal import Decimal
from sqlalchemy.orm import Session
from fastapi import HTTPException, status, Response, Depends
from ..models import orders as model
from ..models import customers as customer_model
from ..models import order_details as order_detail_model
from ..models import sandwiches as sandwich_model
from .order_details import use_ingredients
from .customer_features_controller import compute_discount, find_valid_promo
from sqlalchemy.exc import SQLAlchemyError


def create(db: Session, request):
    new_item = model.Order(
        customer_id=request.customer_id,
        promo_id=request.promo_id,
        tracking_number=request.tracking_number,
        order_status=request.order_status,
        total_price=request.total_price,
        order_type=request.order_type,
        table_number=getattr(request, "table_number", None),
        preferred_pickup_time=getattr(request, "preferred_pickup_time", None),
        delivery_address=getattr(request, "delivery_address", None)
    )

    try:
        db.add(new_item)
        db.commit()
        db.refresh(new_item)
    except SQLAlchemyError as e:
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)

    return new_item


def read_all(db: Session):
    try:
        result = db.query(model.Order).all()
    except SQLAlchemyError as e:
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return result


def read_one(db: Session, item_id):
    try:
        item = db.query(model.Order).filter(model.Order.id == item_id).first()
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
    except SQLAlchemyError as e:
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return item


def update(db: Session, item_id, request):
    try:
        item = db.query(model.Order).filter(model.Order.id == item_id)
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
        item = db.query(model.Order).filter(model.Order.id == item_id)
        if not item.first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
        item.delete(synchronize_session=False)
        db.commit()
    except SQLAlchemyError as e:
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

def track_order(db: Session, tracking_number: str):
    try:
        item = db.query(model.Order).filter(model.Order.tracking_number == tracking_number).first()
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tracking number not found!")
    except SQLAlchemyError as e:
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return item


def checkout(db: Session, request):
    try:
        # 1. guest contact info (no password, no login); reuse it if this email has ordered before
        customer = None
        if request.email:
            customer = db.query(customer_model.Customer).filter(
                customer_model.Customer.email == request.email
            ).first()
        if not customer:
            customer = customer_model.Customer(
                name=request.name,
                email=request.email,
                phone=request.phone_number,
                address=request.address
            )

        # 2. make sure every item is on the menu
        menu = {}
        for item in request.items:
            sandwich = db.query(sandwich_model.Sandwich).filter(
                sandwich_model.Sandwich.id == item.menu_item_id
            ).first()
            if not sandwich:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                    detail=f"Menu item {item.menu_item_id} not found!")
            menu[item.menu_item_id] = sandwich


        promo = find_valid_promo(db, request.promo_code)[0] if request.promo_code else None


        use_ingredients(db, [(item.menu_item_id, item.amount) for item in request.items])


        new_order = model.Order(
            customer=customer,
            tracking_number=f"TRK-{uuid.uuid4().hex[:8].upper()}",
            order_status="Pending",
            order_type=request.order_type,
            table_number=request.table_number if request.order_type == "dine_in" else None,
            preferred_pickup_time=request.preferred_pickup_time if request.order_type == "takeout" else None,
            delivery_address=request.address if request.order_type == "delivery" else None,
            total_price=0
        )

        # 5. one line per item; the price comes from the menu, not from the request
        total = 0
        for item in request.items:
            sandwich = menu[item.menu_item_id]
            subtotal = sandwich.price * item.amount
            total += subtotal
            new_order.order_details.append(order_detail_model.OrderDetail(
                sandwich=sandwich,
                amount=item.amount,
                subtotal=subtotal,
                special_instructions=item.special_instructions
            ))
        if promo is not None:
            discount = compute_discount(promo, float(total))[2]
            total = Decimal(str(round(float(total) - discount, 2)))
            new_order.promotion = promo
        new_order.total_price = total

        # 6. one add + one commit saves the customer, the order, every line and the stock changes together
        db.add(new_order)
        db.commit()
        db.refresh(new_order)
    except SQLAlchemyError as e:
        db.rollback()
        error = str(e.__dict__['orig'])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)

    return new_order
