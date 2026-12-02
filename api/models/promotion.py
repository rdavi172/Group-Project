from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String
from sqlalchemy.orm import relationship
from ..dependencies.database import Base


# =====================================================================
# PRESENTATION SECTION [AJ - Promo Codes]: SQLAlchemy Promotion Model
# Talking point: Defines promotional codes with percentage or flat
# discounts, expiration dates, and active status linked to Orders.
# =====================================================================
class Promotion(Base):
    __tablename__ = "promotions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    code = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(String(255), nullable=True)

    # Supports either percentage discount (e.g., 20.0 for 20%) or flat discount (e.g., 5.0 for $5.00)
    discount_percent = Column(Float, nullable=True)
    discount_amount = Column(Float, nullable=True)

    expiration_date = Column(DateTime, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # Matches `promotion = relationship("Promotion", back_populates="orders")` in models/order.py
    orders = relationship("Order", back_populates="promotion")