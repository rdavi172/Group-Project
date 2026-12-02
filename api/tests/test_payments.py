import pytest
from decimal import Decimal
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from ..controllers import payments as controller
from ..schemas import payment as schema
from ..models import orders as order_model
from ..models import payment as payment_model
from ..models import model_loader  # imports every model so SQLAlchemy can resolve relationships


@pytest.fixture
def db_session(mocker):
    return mocker.Mock()


def test_card_payment_charges_order_total_and_keeps_only_last_four(db_session):
    order = order_model.Order(id=1, total_price=Decimal("18.75"))
    db_session.query.return_value.filter.return_value.first.return_value = order
    request = schema.PaymentCreate(order_id=1, payment_type="Credit Card", card_last_four="4242")

    payment = controller.create(db_session, request)

    assert payment.amount == Decimal("18.75")
    assert payment.card_information == "**** 4242"
    assert payment.transaction_status == "Approved"
    db_session.commit.assert_called_once()


def test_order_cannot_be_paid_twice(db_session):
    order = order_model.Order(id=1, total_price=Decimal("18.75"))
    order.payment = payment_model.Payment(payment_type="Cash", amount=Decimal("18.75"))
    db_session.query.return_value.filter.return_value.first.return_value = order
    request = schema.PaymentCreate(order_id=1, payment_type="Debit Card", card_last_four="1234")

    with pytest.raises(HTTPException) as exc:
        controller.create(db_session, request)

    assert exc.value.status_code == 409
    db_session.commit.assert_not_called()


def test_cash_payment_is_pending_with_no_card_details(db_session):
    db_session.query.return_value.filter.return_value.first.return_value = order_model.Order(id=1, total_price=Decimal("17.00"))

    payment = controller.create(db_session, schema.PaymentCreate(order_id=1, payment_type="Cash"))

    assert payment.transaction_status == "Pending"
    assert payment.card_information is None
    assert payment.amount == Decimal("17.00")


def test_amount_sent_in_the_request_is_ignored(db_session):
    db_session.query.return_value.filter.return_value.first.return_value = order_model.Order(id=1, total_price=Decimal("18.75"))
    request = schema.PaymentCreate.model_validate(
        {"order_id": 1, "payment_type": "Credit Card", "card_last_four": "4242", "amount": 0.01}
    )

    payment = controller.create(db_session, request)

    assert payment.amount == Decimal("18.75")


def test_unknown_order_returns_404(db_session):
    db_session.query.return_value.filter.return_value.first.return_value = None

    with pytest.raises(HTTPException) as exc:
        controller.create(db_session, schema.PaymentCreate(order_id=999, payment_type="Cash"))

    assert exc.value.status_code == 404
    db_session.add.assert_not_called()


def test_order_with_nothing_to_pay_returns_409(db_session):
    db_session.query.return_value.filter.return_value.first.return_value = order_model.Order(id=1, total_price=Decimal("0"))

    with pytest.raises(HTTPException) as exc:
        controller.create(db_session, schema.PaymentCreate(order_id=1, payment_type="Cash"))

    assert exc.value.status_code == 409
    db_session.add.assert_not_called()


def test_database_error_rolls_back_and_returns_400(db_session):
    db_session.query.return_value.filter.return_value.first.return_value = order_model.Order(id=1, total_price=Decimal("17.00"))
    db_session.commit.side_effect = IntegrityError("INSERT", {}, Exception("Duplicate entry '1' for key 'order_id'"))

    with pytest.raises(HTTPException) as exc:
        controller.create(db_session, schema.PaymentCreate(order_id=1, payment_type="Cash"))

    assert exc.value.status_code == 400
    db_session.rollback.assert_called_once()


@pytest.mark.parametrize("bad_request", [
    {"order_id": 1, "payment_type": "Credit Card"},                                       # card with no digits
    {"order_id": 1, "payment_type": "Credit Card", "card_last_four": "4111111111111111"},  # full card number
    {"order_id": 1, "payment_type": "Cash", "card_last_four": "4242"},                    # cash with card details
    {"order_id": 1, "payment_type": "Bitcoin"},                                           # method we don't take
])
def test_bad_payment_requests_are_rejected(bad_request):
    with pytest.raises(ValidationError):
        schema.PaymentCreate(**bad_request)
