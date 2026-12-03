import pytest
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from ..dependencies.database import Base, get_db
from ..main import app
from ..models import model_loader  # registers every model's table on Base
from ..models.sandwiches import Sandwich


@pytest.fixture
def client():
    # the app's real tables in an in-memory SQLite database, so no MySQL is needed
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    with Session() as db:
        db.add_all([
            Sandwich(id=1, sandwich_name="BLT", price=8.50, food_category="classic"),
            Sandwich(id=2, sandwich_name="Club", price=10.25, food_category="classic"),
            Sandwich(id=3, sandwich_name="Veggie Wrap", price=7.00, food_category="vegan"),
        ])
        db.commit()

    def override_get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)  # not "with TestClient(app)": that runs startup, which connects to MySQL
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def in_days(days):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def order(client, items=((1, 1),), **changes):
    body = {"name": "Sam", "phone_number": "7045550101", "email": "sam@example.com", "order_type": "takeout",
            "items": [{"menu_item_id": item, "amount": amount} for item, amount in items]}
    body.update(changes)
    return client.post("/orders/checkout", json=body)


# ---------- staff: promo codes ----------
def test_staff_can_create_list_update_and_delete_promo_codes(client):
    created = client.post("/promotions/", json={"code": "save20", "discount_percent": 20, "expiration_date": in_days(5)})
    assert created.status_code == 201
    assert created.json()["code"] == "SAVE20"
    assert created.json()["is_expired"] is False

    assert client.post("/promotions/", json={"code": "SAVE20", "discount_percent": 10}).status_code == 409

    updated = client.patch("/promotions/SAVE20", json={"discount_percent": 25, "expiration_date": in_days(30)})
    assert updated.json()["discount_percent"] == 25
    assert updated.json()["remaining_days"] > 29

    assert [p["code"] for p in client.get("/promotions/").json()] == ["SAVE20"]
    assert client.delete("/promotions/SAVE20").status_code == 200
    assert client.get("/promotions/SAVE20").status_code == 404


@pytest.mark.parametrize("bad_promo", [
    {"code": "OLD", "discount_percent": 10, "expiration_date": in_days(0)},  # expires today
    {"code": "BOTH", "discount_percent": 10, "discount_amount": 5},          # two kinds of discount
    {"code": "NONE"},                                                        # no discount at all
    {"code": "BIG", "discount_percent": 150},                                # more than 100%
])
def test_bad_promo_codes_are_rejected(client, bad_promo):
    assert client.post("/promotions/", json=bad_promo).status_code == 422


def test_promo_code_used_by_an_order_cannot_be_deleted(client):
    client.post("/promotions/", json={"code": "FLAT2", "discount_amount": 2})
    order(client, promo_code="FLAT2")
    assert client.delete("/promotions/FLAT2").status_code == 409
    assert client.get("/promotions/FLAT2").json()["times_used"] == 1


# ---------- customer: applying promo codes ----------
def test_promo_codes_apply_once_and_only_before_payment(client):
    client.post("/promotions/", json={"code": "SAVE10", "discount_percent": 10})
    placed = order(client).json()                                            # one BLT: 8.50

    first = client.post(f"/orders/{placed['id']}/promo", json={"code": "save10"})
    assert first.json()["final_total"] == 7.65
    assert client.post(f"/orders/{placed['id']}/promo", json={"code": "SAVE10"}).status_code == 409

    paid = order(client).json()
    client.post("/payments/", json={"order_id": paid["id"], "payment_type": "Cash"})
    assert client.post(f"/orders/{paid['id']}/promo", json={"code": "SAVE10"}).status_code == 409


def test_inactive_promo_codes_cannot_be_used(client):
    client.post("/promotions/", json={"code": "PAUSED", "discount_amount": 2, "expiration_date": in_days(5)})
    client.patch("/promotions/PAUSED", json={"is_active": False})
    placed = order(client).json()

    response = client.post(f"/orders/{placed['id']}/promo", json={"code": "PAUSED"})
    assert response.status_code == 400
    assert response.json()["detail"] == "Promotional code is inactive."


def test_checkout_applies_a_promo_code(client):
    client.post("/promotions/", json={"code": "FLAT2", "discount_amount": 2})
    placed = order(client, items=((1, 2),), promo_code="flat2")              # two BLTs: 17.00

    assert placed.status_code == 200
    assert placed.json()["total_price"] == 15.0
    assert placed.json()["promo_id"] is not None
    assert order(client, promo_code="NOPE").status_code == 404


# ---------- customer + staff: order types ----------
def test_order_types_keep_their_details(client):
    assert order(client, order_type="dine_in", table_number=5).json()["table_number"] == 5
    takeout = order(client, order_type="takeout", preferred_pickup_time="6:30 PM", table_number=9).json()
    assert takeout["preferred_pickup_time"] == "6:30 PM"
    assert takeout["table_number"] is None                                   # only kept for dine_in
    delivery = order(client, order_type="delivery", address="9201 University City Blvd").json()
    assert delivery["delivery_address"] == "9201 University City Blvd"

    assert order(client, order_type="dine_in").status_code == 422            # no table number
    assert order(client, order_type="Delivry").status_code == 422            # not a supported type

    summary = client.get("/orders/by-type").json()
    assert summary["order_summary"] == {"dine_in": 1, "takeout": 1, "delivery": 1}
    only_delivery = client.get("/orders/by-type", params={"order_type": "delivery"}).json()
    assert [o["delivery_address"] for o in only_delivery["orders"]] == ["9201 University City Blvd"]


# ---------- reviews ----------
def test_review_must_be_for_a_dish_in_the_order(client):
    placed = order(client).json()                                            # a BLT only
    assert client.post("/reviews/", json={"sandwich_id": 1, "rating": 5, "order_id": placed["id"]}).status_code == 201
    assert client.post("/reviews/", json={"sandwich_id": 3, "rating": 2, "order_id": placed["id"]}).status_code == 400


def test_staff_review_list_and_dissatisfaction_report(client):
    order(client, items=((1, 25),))                                          # the BLT sells well
    client.post("/reviews/", json={"sandwich_id": 1, "rating": 5, "comment": "Great"})
    client.post("/reviews/", json={"sandwich_id": 2, "rating": 1, "comment": "Arrived cold and soggy"})
    client.post("/reviews/", json={"sandwich_id": 2, "rating": 2, "comment": "Too cold"})

    complaints = client.get("/reviews/", params={"complaints_only": True}).json()
    assert complaints["total_reviews"] == 2
    assert complaints["reviews"][0]["status"] == "Dissatisfied"
    assert "cold" in complaints["reviews"][0]["dissatisfaction_reasons"]

    report = client.get("/reviews/dissatisfaction").json()
    flagged = {dish["sandwich_name"]: dish for dish in report["flagged_dishes"]}
    assert "BLT" not in flagged                                              # ordered 25 times, rated 5
    assert flagged["Club"]["has_customer_complaints"] and flagged["Club"]["complaint_count"] == 2
    assert flagged["Veggie Wrap"]["less_popular"] and flagged["Veggie Wrap"]["order_count"] == 0
    assert report["overall_dissatisfaction_reasons"]["cold"] == 2


# ---------- customer menu, revenue, docs ----------
def test_menu_shows_order_types_and_only_usable_promo_codes(client):
    client.post("/promotions/", json={"code": "LIVE", "discount_percent": 10})
    client.post("/promotions/", json={"code": "PAUSED", "discount_percent": 10, "is_active": False})

    menu = client.get("/menu").json()
    assert [t["type"] for t in menu["supported_order_types"]] == ["dine_in", "takeout", "delivery"]
    assert [p["code"] for p in menu["active_promotions"]] == ["LIVE"]
    assert len(menu["menu"]) == 3


def test_daily_revenue_shows_what_was_actually_paid(client):
    paid = order(client, items=((1, 2),)).json()                             # 17.00, paid by card
    order(client, items=((2, 1),))                                           # 10.25, not paid yet
    client.post("/payments/", json={"order_id": paid["id"], "payment_type": "Credit Card", "card_last_four": "4242"})

    revenue = client.get("/orders/revenue/daily", params={"date": paid["order_date"][:10]}).json()
    assert revenue["total_price"] == 27.25
    assert revenue["paid_total"] == 17.0
    assert revenue["paid_order_count"] == 1


def test_root_opens_the_docs(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/docs"
