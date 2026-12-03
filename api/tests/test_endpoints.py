import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from ..controllers import orders as orders_controller
from ..controllers import payments as payments_controller
from ..dependencies.database import get_db
from ..routers import index
from ..schemas import orders as order_schema
from ..schemas import payment as payment_schema


@pytest.fixture
def client(mocker):
    # the app's real routes, but get_db hands out a mock instead of a MySQL session
    app = FastAPI()
    index.load_routes(app)
    app.dependency_overrides[get_db] = lambda: mocker.Mock()
    return TestClient(app)


ORDER = {"id": 1, "customer_id": 1, "tracking_number": "TRK-1A2B3C4D", "order_status": "Pending",
         "total_price": 17.0, "order_type": "takeout", "order_details": [], "payment": None}
PAYMENT = {"id": 1, "order_id": 1, "payment_type": "Credit Card", "card_information": "**** 4242",
           "amount": 17.0, "transaction_status": "Approved"}


def test_checkout_endpoint_hands_the_request_to_the_controller(client, mocker):
    checkout = mocker.patch.object(orders_controller, "checkout", return_value=ORDER)

    response = client.post("/orders/checkout", json={
        "name": "Sam", "phone_number": "7045550101", "order_type": "takeout",
        "items": [{"menu_item_id": 1, "amount": 2}]
    })

    assert response.status_code == 200
    assert response.json()["tracking_number"] == "TRK-1A2B3C4D"
    request = checkout.call_args.kwargs["request"]
    assert isinstance(request, order_schema.GuestCheckout)
    assert request.items[0].amount == 2


def test_checkout_endpoint_rejects_a_bad_body_before_the_controller(client, mocker):
    checkout = mocker.patch.object(orders_controller, "checkout")

    response = client.post("/orders/checkout", json={"name": "Sam", "phone_number": "7045550101",
                                                      "order_type": "takeout", "items": []})

    assert response.status_code == 422
    checkout.assert_not_called()


def test_payment_endpoint_hands_the_request_to_the_controller(client, mocker):
    create = mocker.patch.object(payments_controller, "create", return_value=PAYMENT)

    response = client.post("/payments/", json={"order_id": 1, "payment_type": "Credit Card", "card_last_four": "4242"})

    assert response.status_code == 200
    assert response.json()["card_information"] == "**** 4242"
    assert isinstance(create.call_args.kwargs["request"], payment_schema.PaymentCreate)


def test_payment_endpoint_rejects_a_full_card_number_before_the_controller(client, mocker):
    create = mocker.patch.object(payments_controller, "create")

    response = client.post("/payments/", json={"order_id": 1, "payment_type": "Credit Card",
                                               "card_last_four": "4111111111111111"})

    assert response.status_code == 422
    create.assert_not_called()
