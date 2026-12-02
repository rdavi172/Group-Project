from datetime import datetime
import pytest
from sqlalchemy import Column, DateTime, Float, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

from ..controllers import orders as controller


# =====================================================================
# PRESENTATION SECTION [AJ - Order Tests]: Isolated Order Controller Test
# Talking point: Validates order creation against an in-memory SQLite
# session so tests stay fast and isolated from live database state.
# =====================================================================
OrderTestBase = declarative_base()


class Order(OrderTestBase):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, nullable=True)
    promo_id = Column(Integer, nullable=True)
    order_date = Column(DateTime, nullable=False, default=datetime.utcnow)
    tracking_number = Column(String(100), nullable=True)
    order_status = Column(String(50), nullable=False, default="Pending")
    total_price = Column(Float, nullable=False, default=0.0)
    order_type = Column(String(50), nullable=False, default="Delivery")
    description = Column(String(255), nullable=True)


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    OrderTestBase.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        OrderTestBase.metadata.drop_all(bind=engine)


def test_create_order(db_session):
    order_object = Order(
        customer_id=1,
        tracking_number="TRK-2001",
        order_status="Pending",
        order_type="Delivery",
        total_price=18.50,
        description="Test order",
    )

    created_order = controller.create(db_session, order_object)

    assert created_order is not None
    assert created_order.id is not None
    assert created_order.tracking_number == "TRK-2001"
    assert created_order.total_price == pytest.approx(18.50)
    assert created_order.description == "Test order"