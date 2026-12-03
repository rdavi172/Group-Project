import pytest
from decimal import Decimal
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from ..controllers import orders as controller
from ..schemas import orders as schema
from ..models import customers as customer_model
from ..models import sandwiches as sandwich_model
from ..models import model_loader  # imports every model so SQLAlchemy can resolve relationships


@pytest.fixture
def db_session(mocker):
    return mocker.Mock()


def test_guest_checkout_builds_order_with_total_and_tracking_number(db_session):
    blt = sandwich_model.Sandwich(id=1, sandwich_name="BLT", price=Decimal("8.50"))
    db_session.query.return_value.filter.return_value.first.return_value = blt   # menu lookup
    db_session.query.return_value.filter.return_value.all.return_value = []      # no recipe rows -> nothing to check

    request = schema.GuestCheckout(
        name="Sam", phone_number="7045550101", order_type="takeout",
        items=[{"menu_item_id": 1, "amount": 2}]
    )
    order = controller.checkout(db_session, request)

    assert order.total_price == Decimal("17.00")
    assert order.tracking_number.startswith("TRK-")
    assert order.customer.name == "Sam"
    assert len(order.order_details) == 1
    db_session.commit.assert_called_once()


def sam(**changes):
    request = {"name": "Sam", "phone_number": "7045550101", "order_type": "takeout",
               "items": [{"menu_item_id": 1, "amount": 1}]}
    return schema.GuestCheckout(**{**request, **changes})


def test_checkout_totals_every_item_from_menu_prices(db_session):
    blt = sandwich_model.Sandwich(id=1, sandwich_name="BLT", price=Decimal("8.50"))
    club = sandwich_model.Sandwich(id=2, sandwich_name="Club", price=Decimal("10.25"))
    db_session.query.return_value.filter.return_value.first.side_effect = [blt, club]
    db_session.query.return_value.filter.return_value.all.return_value = []

    order = controller.checkout(db_session, sam(items=[{"menu_item_id": 1, "amount": 2},
                                                       {"menu_item_id": 2, "amount": 1}]))

    assert [line.subtotal for line in order.order_details] == [Decimal("17.00"), Decimal("10.25")]
    assert order.total_price == Decimal("27.25")


def test_returning_email_reuses_the_same_customer(db_session):
    returning = customer_model.Customer(id=7, name="Sam", email="sam@example.com")
    blt = sandwich_model.Sandwich(id=1, sandwich_name="BLT", price=Decimal("8.50"))
    db_session.query.return_value.filter.return_value.first.side_effect = [returning, blt]  # email lookup, then menu
    db_session.query.return_value.filter.return_value.all.return_value = []

    order = controller.checkout(db_session, sam(email="sam@example.com"))

    assert order.customer is returning


def test_unknown_menu_item_returns_404_and_saves_nothing(db_session):
    db_session.query.return_value.filter.return_value.first.return_value = None

    with pytest.raises(HTTPException) as exc:
        controller.checkout(db_session, sam(items=[{"menu_item_id": 99, "amount": 1}]))

    assert exc.value.status_code == 404
    db_session.add.assert_not_called()
    db_session.commit.assert_not_called()


def test_not_enough_ingredients_returns_409_and_saves_nothing(db_session, mocker):
    blt = sandwich_model.Sandwich(id=1, sandwich_name="BLT", price=Decimal("8.50"))
    bread = mocker.Mock(ingredient="Bread", amount=1, unit="slices")
    db_session.query.return_value.filter.return_value.first.return_value = blt
    db_session.query.return_value.filter.return_value.all.return_value = [mocker.Mock(amount=2, resource=bread)]

    with pytest.raises(HTTPException) as exc:
        controller.checkout(db_session, sam())

    assert exc.value.status_code == 409
    assert bread.amount == 1
    db_session.add.assert_not_called()
    db_session.commit.assert_not_called()


def test_database_error_rolls_back_and_returns_400(db_session):
    blt = sandwich_model.Sandwich(id=1, sandwich_name="BLT", price=Decimal("8.50"))
    db_session.query.return_value.filter.return_value.first.return_value = blt
    db_session.query.return_value.filter.return_value.all.return_value = []
    db_session.commit.side_effect = IntegrityError("INSERT", {}, Exception("Duplicate entry"))

    with pytest.raises(HTTPException) as exc:
        controller.checkout(db_session, sam())

    assert exc.value.status_code == 400
    db_session.rollback.assert_called_once()


@pytest.mark.parametrize("bad_change", [
    {"items": []},                                       # nothing ordered
    {"items": [{"menu_item_id": 1, "amount": 0}]},       # zero of something
    {"name": ""},                                        # no name
    {"phone_number": "123"},                             # too short to call back
    {"order_type": "banana"},                            # not dine_in, takeout, or delivery
    {"order_type": "dine_in"},                           # dine-in without a table number
])
def test_bad_checkout_requests_are_rejected(bad_change):
    with pytest.raises(ValidationError):
        sam(**bad_change)


def test_delivery_with_address_is_accepted():
    request = sam(order_type="delivery", address="9201 University City Blvd")
    assert request.address == "9201 University City Blvd"


def test_delivery_without_address_is_rejected():
    with pytest.raises(ValidationError):
        schema.GuestCheckout(
            name="Sam", phone_number="7045550101", order_type="delivery",
            items=[{"menu_item_id": 1, "amount": 1}]
        )


def test_checkout_keeps_only_the_details_for_its_order_type(db_session):
    blt = sandwich_model.Sandwich(id=1, sandwich_name="BLT", price=Decimal("8.50"))
    db_session.query.return_value.filter.return_value.first.return_value = blt
    db_session.query.return_value.filter.return_value.all.return_value = []

    order = controller.checkout(db_session, sam(order_type="dine_in", table_number=5, preferred_pickup_time="6 PM"))

    assert order.table_number == 5
    assert order.preferred_pickup_time is None   # only kept for takeout
    assert order.delivery_address is None        # only kept for delivery
