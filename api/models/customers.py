from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.orm import relationship
from ..dependencies.database import Base


# =====================================================================
# PRESENTATION SECTION [Customer Orders]: SQLAlchemy Customer Model
# Talking point: Stores customer contact details for orders (including
# guest/checkout customers) and links to their order history.
# =====================================================================
class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(120), nullable=False)
    phone = Column(String(30), nullable=True)
    email = Column(String(150), nullable=True, index=True)
    address = Column(String(255), nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # Matches `customer = relationship("Customer", back_populates="orders")` in models/order.py
    orders = relationship("Order", back_populates="customer")