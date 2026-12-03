from datetime import date, datetime, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

from ..controllers import customer_features_controller as cust_ctrl
from ..controllers import order_reports_controller as rep_ctrl
from ..dependencies.database import get_db
from ..main import app
from ..schemas.customer_features import ReviewCreate


# =====================================================================
# PRESENTATION SECTION [AJ - Test Setup]: Isolated In-Memory DB Fixture
# Talking point: Uses an in-memory SQLite database and overrides get_db
# so tests run deterministically without mutating live MySQL data.
# =====================================================================
TestBase = declarative_base()


class Customer(TestBase):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False, default="Test Customer")
    email = Column(String(150), nullable=True)


class Sandwich(TestBase):
    __tablename__ = "sandwiches"

    id = Column(Integer, primary_key=True, index=True)
    sandwich_name = Column(String(100), nullable=True)
    price = Column(Float, nullable=False, default=10.0)


class Promotion(TestBase):
    __tablename__ = "promotions"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(50), unique=True, nullable=False)
    discount_percent = Column(Float, nullable=True)
    discount_amount = Column(Float, nullable=True)
    expiration_date = Column(DateTime, nullable=True)
    is_active = Column(Integer, default=1)


class Order(TestBase):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    promo_id = Column(Integer, ForeignKey("promotions.id"), nullable=True)
    order_date = Column(DateTime, nullable=False, default=datetime.utcnow)
    tracking_number = Column(String(100), nullable=True)
    order_status = Column(String(50), nullable=False, default="Completed")
    total_price = Column(Float, nullable=False, default=0.0)
    order_type = Column(String(50), nullable=False, default="Delivery")


class Review(TestBase):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    sandwich_id = Column(Integer, ForeignKey("sandwiches.id"), nullable=False)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    customer_name = Column(String(100), nullable=False, default="Guest")
    rating = Column(Integer, nullable=False)
    comment = Column(String(1000), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


def _patch_controllers(monkeypatch):
    monkeypatch.setattr(rep_ctrl, "Order", Order)
    monkeypatch.setattr(rep_ctrl, "Sandwich", Sandwich)

    monkeypatch.setattr(cust_ctrl, "Order", Order)
    monkeypatch.setattr(cust_ctrl, "Sandwich", Sandwich)
    monkeypatch.setattr(cust_ctrl, "Review", Review)
    if hasattr(cust_ctrl, "_get_promotion_model"):
        monkeypatch.setattr(cust_ctrl, "_get_promotion_model", lambda: Promotion)
    if hasattr(cust_ctrl, "Promotion"):
        monkeypatch.setattr(cust_ctrl, "Promotion", Promotion)
    if hasattr(cust_ctrl, "Promotions"):
        monkeypatch.setattr(cust_ctrl, "Promotions", Promotion)


@pytest.fixture()
def db_session(monkeypatch):
    _patch_controllers(monkeypatch)
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    TestBase.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        TestBase.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session, monkeypatch):
    _patch_controllers(monkeypatch)

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    # not "with TestClient(app)": that runs the startup hook, which needs a running MySQL server
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_data(db_session):
    c1 = Customer(id=10, name="Customer One", email="c1@example.com")
    c2 = Customer(id=11, name="Customer Two", email="c2@example.com")
    c3 = Customer(id=12, name="Customer Three", email="c3@example.com")
    c4 = Customer(id=13, name="Customer Four", email="c4@example.com")
    c5 = Customer(id=14, name="Customer Five", email="c5@example.com")

    s1 = Sandwich(id=1, sandwich_name="Spicy Turkey Melt", price=11.50)
    s2 = Sandwich(id=2, sandwich_name="Garden Veggie Panini", price=9.75)

    o1 = Order(
        id=1,
        customer_id=c1.id,
        order_status="Completed",
        order_type="Delivery",
        tracking_number="TRK-1001",
        total_price=25.00,
        order_date=datetime(2026, 12, 1, 12, 15, 0),
    )
    o2 = Order(
        id=2,
        customer_id=c2.id,
        order_status="Completed",
        order_type="Takeout",
        tracking_number="TRK-1002",
        total_price=15.50,
        order_date=datetime(2026, 12, 1, 18, 45, 0),
    )
    o3_cancelled = Order(
        id=3,
        customer_id=c3.id,
        order_status="Cancelled",
        order_type="Delivery",
        tracking_number="TRK-1003",
        total_price=30.00,
        order_date=datetime(2026, 12, 1, 19, 0, 0),
    )
    o4_earlier = Order(
        id=4,
        customer_id=c4.id,
        order_status="Completed",
        order_type="Takeout",
        tracking_number="TRK-0999",
        total_price=50.00,
        order_date=datetime(2026, 11, 30, 14, 0, 0),
    )
    o5_later = Order(
        id=5,
        customer_id=c5.id,
        order_status="Pending",
        order_type="Delivery",
        tracking_number="TRK-1005",
        total_price=20.00,
        order_date=datetime(2026, 12, 2, 10, 0, 0),
    )

    valid_pct_promo = Promotion(
        id=1,
        code="SAVE20",
        discount_percent=20.0,
        discount_amount=None,
        expiration_date=datetime.utcnow() + timedelta(days=7),
        is_active=1,
    )
    valid_flat_promo = Promotion(
        id=2,
        code="FLAT5",
        discount_percent=None,
        discount_amount=5.0,
        expiration_date=datetime.utcnow() + timedelta(days=3),
        is_active=1,
    )
    expired_promo = Promotion(
        id=3,
        code="OLD10",
        discount_percent=10.0,
        discount_amount=None,
        expiration_date=datetime.utcnow() - timedelta(days=2),
        is_active=1,
    )

    db_session.add_all(
        [
            c1,
            c2,
            c3,
            c4,
            c5,
            s1,
            s2,
            o1,
            o2,
            o3_cancelled,
            o4_earlier,
            o5_later,
            valid_pct_promo,
            valid_flat_promo,
            expired_promo,
        ]
    )
    db_session.commit()

    return {
        "target_day": date(2026, 12, 1),
        "sandwich_id": s1.id,
        "order_id": o1.id,
    }


# =====================================================================
# PRESENTATION SECTION [AJ - Staff Tests]: Daily Revenue & Date Range
# Talking point: Verifies daily totals exclude cancelled orders and
# date-range queries enforce start_date <= end_date.
# =====================================================================
def test_unit_daily_revenue_excludes_cancelled(db_session, seeded_data):
    result = rep_ctrl.get_daily_revenue(db_session, target_date=seeded_data["target_day"])
    assert result.report_date == seeded_data["target_day"]
    assert result.order_count == 2
    assert result.total_price == pytest.approx(40.50)


def test_endpoint_orders_in_date_range_and_validation(client, seeded_data):
    ok_resp = client.get(
        "/orders/range",
        params={"start_date": "2026-12-01", "end_date": "2026-12-02"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["order_count"] == 4

    bad_resp = client.get(
        "/orders/range",
        params={"start_date": "2026-12-05", "end_date": "2026-12-01"},
    )
    assert bad_resp.status_code == 400


# =====================================================================
# PRESENTATION SECTION [AJ - Customer Tests]: Reviews & Promo Codes
# Talking point: Tests review creation/average calculation, rating bounds,
# and valid vs. expired/unknown promo codes on an order.
# =====================================================================
def test_unit_create_and_list_reviews_average(db_session, seeded_data):
    sandwich_id = seeded_data["sandwich_id"]
    cust_ctrl.create_review(
        db_session,
        ReviewCreate(
            sandwich_id=sandwich_id,
            order_id=seeded_data["order_id"],
            customer_name="Alex",
            rating=5,
            comment="Great spice level.",
        ),
    )
    cust_ctrl.create_review(
        db_session,
        ReviewCreate(
            sandwich_id=sandwich_id,
            customer_name="Sam",
            rating=3,
            comment="Solid overall.",
        ),
    )

    summary = cust_ctrl.list_reviews_for_sandwich(db_session, sandwich_id=sandwich_id)
    assert summary.review_count == 2
    assert summary.average_rating == pytest.approx(4.0)


def test_endpoint_apply_promo_valid_expired_and_unknown(client, seeded_data):
    order_id = seeded_data["order_id"]

    ok_resp = client.post(f"/orders/{order_id}/promo", json={"code": "FLAT5"})
    assert ok_resp.status_code == 200
    assert ok_resp.json()["final_total"] == pytest.approx(20.00)

    exp_resp = client.post(f"/orders/{order_id}/promo", json={"code": "OLD10"})
    assert exp_resp.status_code == 400

    missing_resp = client.post(f"/orders/{order_id}/promo", json={"code": "NOPE99"})
    assert missing_resp.status_code == 404