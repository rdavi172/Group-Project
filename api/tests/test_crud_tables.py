import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from ..dependencies.database import Base, get_db
from ..main import app
from ..models import model_loader  # registers every model's table on Base
from ..models.recipes import Recipe
from ..models.resources import Resource
from ..models.sandwiches import Sandwich

BACON, LETTUCE, TOMATO = 1, 2, 3
BLT, VEGGIE_WRAP, SEASONAL = 1, 2, 3


@pytest.fixture
def client():
    # the app's real tables in an in-memory SQLite database, so no MySQL is needed
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def enforce_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")  # refuse deletes the way MySQL does

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    with Session() as db:
        db.add_all([
            Sandwich(id=BLT, sandwich_name="BLT", price=8.50, food_category="classic"),
            Sandwich(id=VEGGIE_WRAP, sandwich_name="Veggie Wrap", price=7.00, food_category="vegetarian"),
            Sandwich(id=SEASONAL, sandwich_name="Seasonal Special", price=9.00, food_category="classic"),
            Resource(id=BACON, ingredient="Bacon", amount=5, unit="slices"),
            Resource(id=LETTUCE, ingredient="Lettuce", amount=10, unit="leaves"),
            Resource(id=TOMATO, ingredient="Tomato", amount=8, unit="slices"),
        ])
        db.flush()
        db.add_all([
            Recipe(sandwich_id=BLT, resource_id=BACON, amount=3),
            Recipe(sandwich_id=BLT, resource_id=LETTUCE, amount=1),
            Recipe(sandwich_id=SEASONAL, resource_id=LETTUCE, amount=2),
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


def checkout(client, items=((VEGGIE_WRAP, 1),)):
    return client.post("/orders/checkout", json={
        "name": "Sam", "phone_number": "7045550101", "order_type": "takeout",
        "items": [{"menu_item_id": item, "amount": amount} for item, amount in items]})


# ---------- every table has create, read, update and delete ----------
TABLE_ROUTES = {
    "customers": "/customers", "orders": "/orders", "order_details": "/orderdetails",
    "payments": "/payments", "promotions": "/promotions", "recipes": "/recipes",
    "resources": "/resources", "reviews": "/reviews", "sandwiches": "/sandwiches",
}


def test_every_table_has_crud_routes():
    assert set(TABLE_ROUTES) == set(Base.metadata.tables), "a table was added or removed: update TABLE_ROUTES"
    paths = app.openapi()["paths"]
    for table, prefix in TABLE_ROUTES.items():
        collection = paths[prefix + "/"]
        item = next(ops for path, ops in paths.items()
                    if path.startswith(prefix + "/{") and path.count("/") == 2)
        assert "post" in collection, f"{table}: no create"
        assert "get" in collection and "get" in item, f"{table}: no read"
        assert "put" in item or "patch" in item, f"{table}: no update"
        assert "delete" in item, f"{table}: no delete"


# ---------- customers ----------
def test_customer_crud(client):
    created = client.post("/customers/", json={"name": "Dana Lee", "phone": "7045550199", "email": "dana@example.com"})
    assert created.status_code == 201
    customer_id = created.json()["id"]

    assert client.get(f"/customers/{customer_id}").json()["email"] == "dana@example.com"
    assert [c["name"] for c in client.get("/customers/", params={"name": "dana"}).json()] == ["Dana Lee"]

    updated = client.put(f"/customers/{customer_id}", json={"address": "9201 University City Blvd"})
    assert updated.json()["address"] == "9201 University City Blvd"
    assert updated.json()["name"] == "Dana Lee"  # fields left out stay as they were

    assert client.delete(f"/customers/{customer_id}").status_code == 204
    assert client.get(f"/customers/{customer_id}").status_code == 404


@pytest.mark.parametrize("bad_customer", [
    {"name": ""},                               # no name
    {"name": "Al", "email": "not-an-email"},    # bad email
    {"name": "Al", "phone": "12"},              # too short to be a phone number
])
def test_bad_customer_input_is_rejected(client, bad_customer):
    assert client.post("/customers/", json=bad_customer).status_code == 422


def test_customer_name_cant_be_cleared(client):
    customer_id = client.post("/customers/", json={"name": "Dana"}).json()["id"]
    assert client.put(f"/customers/{customer_id}", json={"name": None}).status_code == 422


def test_customer_with_orders_cant_be_deleted(client):
    customer_id = checkout(client).json()["customer_id"]
    response = client.delete(f"/customers/{customer_id}")
    assert response.status_code == 409
    assert "1 order" in response.json()["detail"]


# ---------- resources (ingredients) ----------
def test_resource_crud_and_low_stock_list(client):
    created = client.post("/resources/", json={"ingredient": "Cheddar", "amount": 2, "unit": "slices"})
    assert created.status_code == 201
    cheddar = created.json()["id"]

    assert client.post("/resources/", json={"ingredient": "Cheddar", "amount": 1, "unit": "slices"}).status_code == 409
    assert client.get(f"/resources/{cheddar}").json()["ingredient"] == "Cheddar"
    assert [r["ingredient"] for r in client.get("/resources/", params={"low_stock_below": 6}).json()] == ["Bacon", "Cheddar"]

    assert client.put(f"/resources/{cheddar}", json={"amount": 40}).json()["amount"] == 40
    assert client.delete(f"/resources/{cheddar}").status_code == 204
    assert client.get(f"/resources/{cheddar}").status_code == 404


def test_restocking_clears_the_insufficient_ingredients_alert(client):
    short = checkout(client, items=((BLT, 2),))  # 2 BLTs need 6 bacon; 5 in stock
    assert short.status_code == 409
    assert "Bacon: need 6 slices, only 5 in stock" in short.json()["detail"]["missing"]

    client.put(f"/resources/{BACON}", json={"amount": 20})
    assert checkout(client, items=((BLT, 2),)).status_code == 200
    assert client.get(f"/resources/{BACON}").json()["amount"] == 14


def test_ingredient_used_in_a_recipe_cant_be_deleted(client):
    response = client.delete(f"/resources/{LETTUCE}")
    assert response.status_code == 409
    assert "BLT, Seasonal Special" in response.json()["detail"]


def test_bad_resource_input_is_rejected(client):
    assert client.post("/resources/", json={"ingredient": "Ham", "amount": -1, "unit": "slices"}).status_code == 422
    assert client.put(f"/resources/{BACON}", json={"unit": None}).status_code == 422


# ---------- recipes ----------
def test_recipe_crud(client):
    created = client.post("/recipes/", json={"sandwich_id": BLT, "resource_id": TOMATO, "amount": 2})
    assert created.status_code == 201
    recipe = created.json()
    assert recipe["sandwich"]["sandwich_name"] == "BLT" and recipe["resource"]["ingredient"] == "Tomato"

    blt_ingredients = [r["resource"]["ingredient"] for r in client.get("/recipes/", params={"sandwich_id": BLT}).json()]
    assert blt_ingredients == ["Bacon", "Lettuce", "Tomato"]

    assert client.put(f"/recipes/{recipe['id']}", json={"amount": 3}).json()["amount"] == 3
    assert client.get(f"/recipes/{recipe['id']}").json()["amount"] == 3
    assert client.delete(f"/recipes/{recipe['id']}").status_code == 204
    assert client.get(f"/recipes/{recipe['id']}").status_code == 404


@pytest.mark.parametrize("bad_recipe, expected", [
    ({"sandwich_id": 99, "resource_id": TOMATO, "amount": 1}, 404),   # no such sandwich
    ({"sandwich_id": BLT, "resource_id": 99, "amount": 1}, 404),      # no such ingredient
    ({"sandwich_id": BLT, "resource_id": BACON, "amount": 1}, 409),   # BLT already lists bacon
    ({"sandwich_id": BLT, "resource_id": TOMATO, "amount": 0}, 422),  # uses none of it
])
def test_bad_recipes_are_rejected(client, bad_recipe, expected):
    assert client.post("/recipes/", json=bad_recipe).status_code == expected


def test_recipe_cant_be_moved_onto_an_ingredient_the_sandwich_already_has(client):
    tomato = client.post("/recipes/", json={"sandwich_id": BLT, "resource_id": TOMATO, "amount": 2}).json()["id"]
    assert client.put(f"/recipes/{tomato}", json={"resource_id": BACON}).status_code == 409


# ---------- menu items: a recipe no longer blocks deleting one ----------
def test_menu_item_with_a_recipe_can_be_deleted(client):
    assert client.delete(f"/sandwiches/{SEASONAL}").status_code == 204
    assert client.get("/recipes/", params={"sandwich_id": SEASONAL}).json() == []


def test_menu_item_in_an_order_still_cant_be_deleted(client):
    client.put(f"/resources/{BACON}", json={"amount": 20})
    assert checkout(client, items=((BLT, 1),)).status_code == 200

    assert client.delete(f"/sandwiches/{BLT}").status_code == 409
    assert len(client.get("/recipes/", params={"sandwich_id": BLT}).json()) == 2  # recipe rows kept too


# ---------- payments ----------
def test_payment_crud(client):
    order_id = checkout(client).json()["id"]
    paid = client.post("/payments/", json={"order_id": order_id, "payment_type": "Cash"}).json()
    assert paid["transaction_status"] == "Pending"

    assert [p["id"] for p in client.get("/payments/", params={"order_id": order_id}).json()] == [paid["id"]]
    assert client.get(f"/payments/{paid['id']}").json()["amount"] == 7.0

    approved = client.put(f"/payments/{paid['id']}", json={"transaction_status": "Approved"})
    assert approved.json()["transaction_status"] == "Approved"

    switched = client.put(f"/payments/{paid['id']}", json={"payment_type": "Credit Card", "card_last_four": "4242"})
    assert switched.json()["card_information"] == "**** 4242"

    assert client.delete(f"/payments/{paid['id']}").status_code == 204
    assert client.get(f"/payments/{paid['id']}").status_code == 404
    # the payment was a mistake, so the order can be paid again
    assert client.post("/payments/", json={"order_id": order_id, "payment_type": "Cash"}).status_code == 200


def test_bad_payment_updates_are_rejected(client):
    order_id = checkout(client).json()["id"]
    cash = client.post("/payments/", json={"order_id": order_id, "payment_type": "Cash"}).json()["id"]

    assert client.put(f"/payments/{cash}", json={"transaction_status": "Lost"}).status_code == 422
    assert client.put(f"/payments/{cash}", json={"payment_type": "Debit Card"}).status_code == 422  # no card digits
    assert client.put(f"/payments/{cash}", json={"card_last_four": "4242"}).status_code == 400       # cash has no card
    assert client.put(f"/payments/{cash}", json={"transaction_status": None}).status_code == 422
    assert client.get("/payments/99").status_code == 404
