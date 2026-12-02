import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from ..controllers import sandwiches as controller
from ..models import sandwiches as model
from ..schemas import sandwiches as schema
from ..models import model_loader  # imports every model so SQLAlchemy can resolve relationships


@pytest.fixture
def db_session(mocker):
    return mocker.Mock()


def test_create_sandwich_with_category():
    sandwich = model.Sandwich(
        sandwich_name="Garden Veggie",
        price=9.50,
        food_category="vegan",
    )

    assert sandwich.sandwich_name == "Garden Veggie"
    assert sandwich.price == 9.50
    assert sandwich.food_category == "vegan"


def test_search_by_category(db_session):
    vegan_item = model.Sandwich(
        id=1,
        sandwich_name="Garden Veggie",
        price=9.50,
        food_category="vegan",
    )

    db_session.query.return_value.filter.return_value.all.return_value = [vegan_item]

    results = controller.search_by_category(db_session, "vegan")
    assert len(results) == 1
    assert results[0].food_category == "vegan"


def test_menu_item_price_must_be_positive():
    with pytest.raises(ValidationError):
        schema.SandwichCreate(sandwich_name="Bad Price", price=-5)


def test_create_menu_item_saves_it(db_session):
    request = schema.SandwichCreate(sandwich_name="BLT", price=8.50, food_category="classic")

    item = controller.create(db_session, request)

    assert item.sandwich_name == "BLT"
    assert item.price == 8.50
    db_session.add.assert_called_once_with(item)
    db_session.commit.assert_called_once()


def test_create_duplicate_name_returns_409(db_session):
    db_session.commit.side_effect = IntegrityError("INSERT", {}, Exception("Duplicate entry 'BLT'"))
    request = schema.SandwichCreate(sandwich_name="BLT", price=8.50)

    with pytest.raises(HTTPException) as exc:
        controller.create(db_session, request)

    assert exc.value.status_code == 409
    assert "BLT" in exc.value.detail
    db_session.rollback.assert_called_once()


def test_update_changes_only_the_fields_sent(db_session, mocker):
    found = db_session.query.return_value.filter.return_value
    found.first.return_value = mocker.Mock()
    request = schema.SandwichUpdate(price=9.25)

    controller.update(db_session, 1, request)

    found.update.assert_called_once_with({"price": 9.25}, synchronize_session=False)
    db_session.commit.assert_called_once()


def test_update_to_a_name_already_used_returns_409(db_session, mocker):
    db_session.query.return_value.filter.return_value.first.return_value = mocker.Mock()
    db_session.commit.side_effect = IntegrityError("UPDATE", {}, Exception("Duplicate entry 'Club'"))

    with pytest.raises(HTTPException) as exc:
        controller.update(db_session, 1, schema.SandwichUpdate(sandwich_name="Club"))

    assert exc.value.status_code == 409
    db_session.rollback.assert_called_once()


def test_update_missing_menu_item_returns_404(db_session):
    db_session.query.return_value.filter.return_value.first.return_value = None

    with pytest.raises(HTTPException) as exc:
        controller.update(db_session, 999, schema.SandwichUpdate(price=5))

    assert exc.value.status_code == 404


def test_delete_unused_menu_item_returns_204(db_session, mocker):
    found = db_session.query.return_value.filter.return_value
    found.first.return_value = mocker.Mock()

    response = controller.delete(db_session, 1)

    assert response.status_code == 204
    found.delete.assert_called_once()
    db_session.commit.assert_called_once()



def test_delete_missing_menu_item_returns_404(db_session):
    db_session.query.return_value.filter.return_value.first.return_value = None

    with pytest.raises(HTTPException) as exc:
        controller.delete(db_session, 999)

    assert exc.value.status_code == 404
    db_session.commit.assert_not_called()

@pytest.mark.parametrize("make_bad_request", [
    lambda: schema.SandwichCreate(sandwich_name="", price=5),        # empty name
    lambda: schema.SandwichCreate(sandwich_name="Big", price=150),   # over the 99.99 the column can hold
    lambda: schema.SandwichUpdate(price=0),                          # free sandwich
    lambda: schema.SandwichUpdate(sandwich_name=""),                 # rename to nothing
])
def test_bad_menu_item_input_is_rejected(make_bad_request):
    with pytest.raises(ValidationError):
        make_bad_request()


def test_delete_menu_item_in_use_returns_409(db_session, mocker):
    # the sandwich exists...
    db_session.query.return_value.filter.return_value.first.return_value = mocker.Mock()
    # ...but MySQL refuses the delete because an order references it
    db_session.commit.side_effect = IntegrityError("DELETE", {}, Exception("foreign key constraint fails"))

    with pytest.raises(HTTPException) as exc:
        controller.delete(db_session, 1)

    assert exc.value.status_code == 409
