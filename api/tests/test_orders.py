import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from ..controllers import orders as controller
from ..dependencies.database import Base
from ..models import model_loader  # registers every model's table on Base
from ..models.orders import Order
from ..schemas.orders import OrderCreate


# =====================================================================
# PRESENTATION SECTION [AJ - Order Tests]: Isolated Order Controller Test
# Talking point: Validates order creation against an in-memory SQLite
# session so tests stay fast and isolated from live database state.
# =====================================================================
@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # the app's real tables, so the test always matches the real Order model
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_create_order(db_session):
    request = OrderCreate(
        customer_id=1,
        tracking_number="TRK-2001",
        order_status="Pending",
        order_type="delivery",
        delivery_address="9201 University City Blvd",
        total_price=18.50,
    )

    created_order = controller.create(db_session, request)

    assert created_order is not None
    assert created_order.id is not None
    assert created_order.tracking_number == "TRK-2001"
    assert float(created_order.total_price) == pytest.approx(18.50)
    assert created_order.delivery_address == "9201 University City Blvd"
    assert created_order.order_date is not None


def test_order_date_defaults_to_time_of_insert():
    default = Order.__table__.c.order_date.server_default.arg
    # a fixed string here would stamp every order with the date the table was created
    assert not isinstance(default, str)
    assert str(default) == "now()"
