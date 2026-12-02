from fastapi.testclient import TestClient
import pytest
from ..controllers import orders as controller
from ..main import app
from ..models import orders as model

client = TestClient(app)


@pytest.fixture
def db_session(mocker):
    return mocker.Mock()


def test_create_order_object():
    order_data = {
        "customer_id": 1,
        "tracking_number": "TRK-1001",
        "order_status": "Pending",
        "total_price": 15.99,
        "order_type": "Pickup",
    }

    order_object = model.Order(**order_data)

    assert order_object is not None
    assert order_object.customer_id == 1
    assert order_object.tracking_number == "TRK-1001"
    assert order_object.order_status == "Pending"


def test_track_order(db_session):
    fake_order = model.Order(
        id=1,
        customer_id=1,
        tracking_number="TRK-1001",
        order_status="Preparing",
        total_price=15.99,
        order_type="Pickup",
    )

    db_session.query.return_value.filter.return_value.first.return_value = fake_order

    result = controller.track_order(db_session, "TRK-1001")
    assert result is not None
    assert result.tracking_number == "TRK-1001"
    assert result.order_status == "Preparing"


def test_order_date_defaults_to_time_of_insert():
    default = model.Order.__table__.c.order_date.server_default.arg
    # a fixed string here would stamp every order with the date the table was created
    assert not isinstance(default, str)
    assert str(default) == "now()"
