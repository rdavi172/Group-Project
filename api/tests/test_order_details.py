import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from ..controllers import order_details as controller
from ..schemas import order_details as schema
from ..models import model_loader  # imports every model so SQLAlchemy can resolve relationships


@pytest.fixture
def db_session(mocker):
    return mocker.Mock()


def make_recipe(mocker, uses, ingredient, in_stock, unit):
    resource = mocker.Mock(ingredient=ingredient, amount=in_stock, unit=unit)
    return mocker.Mock(amount=uses, resource=resource)


def test_not_enough_ingredients_returns_409(db_session, mocker):
    bread = make_recipe(mocker, uses=2, ingredient="Bread", in_stock=3, unit="slices")
    db_session.query.return_value.filter.return_value.all.return_value = [bread]
    request = schema.OrderDetailCreate(order_id=1, menu_item_id=1, amount=2, subtotal=17.00)

    with pytest.raises(HTTPException) as exc:
        controller.create(db_session, request)

    assert exc.value.status_code == 409
    assert "Bread: need 4 slices, only 3 in stock" in exc.value.detail["missing"]
    db_session.add.assert_not_called()


def test_enough_ingredients_creates_line_and_deducts_stock(db_session, mocker):
    bread = make_recipe(mocker, uses=2, ingredient="Bread", in_stock=10, unit="slices")
    db_session.query.return_value.filter.return_value.all.return_value = [bread]
    request = schema.OrderDetailCreate(order_id=1, menu_item_id=1, amount=3, subtotal=25.50)

    controller.create(db_session, request)

    assert bread.resource.amount == 4
    db_session.add.assert_called_once()
    db_session.commit.assert_called_once()


def test_shared_ingredient_is_totaled_across_items(db_session, mocker):
    bread = mocker.Mock(ingredient="Bread", amount=4, unit="slices")
    blt_uses_bread = mocker.Mock(amount=2, resource=bread)   # BLT: 2 slices each
    club_uses_bread = mocker.Mock(amount=3, resource=bread)  # Club: 3 slices each
    db_session.query.return_value.filter.return_value.all.side_effect = [[blt_uses_bread], [club_uses_bread]]

    with pytest.raises(HTTPException) as exc:
        controller.use_ingredients(db_session, [(1, 2), (2, 1)])  # 2 BLTs + 1 Club = 7 slices

    assert exc.value.detail["missing"] == ["Bread: need 7 slices, only 4 in stock"]
    assert bread.amount == 4  # nothing taken out


def test_database_error_rolls_back_and_returns_400(db_session):
    db_session.query.return_value.filter.return_value.all.return_value = []
    db_session.commit.side_effect = IntegrityError("INSERT", {}, Exception("foreign key constraint fails"))
    request = schema.OrderDetailCreate(order_id=999, menu_item_id=1, amount=1, subtotal=8.50)

    with pytest.raises(HTTPException) as exc:
        controller.create(db_session, request)

    assert exc.value.status_code == 400
    db_session.rollback.assert_called_once()


@pytest.mark.parametrize("amount", [0, -3])
def test_order_line_amount_must_be_positive(amount):
    with pytest.raises(ValidationError):
        schema.OrderDetailCreate(order_id=1, menu_item_id=1, amount=amount, subtotal=0)
