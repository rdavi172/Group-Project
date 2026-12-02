from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from ..dependencies.database import Base


# =====================================================================
# PRESENTATION SECTION [AJ - Dish Reviews]: SQLAlchemy Review Model
# Talking point: Stores star ratings (1-5), comments, and optional links
# to a specific sandwich and order in MySQL.
# =====================================================================
class Review(Base):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sandwich_id = Column(
        Integer,
        ForeignKey("sandwiches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_id = Column(
        Integer,
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    customer_name = Column(String(100), nullable=False, default="Guest")
    rating = Column(Integer, nullable=False)
    comment = Column(Text, nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    sandwich = relationship("Sandwich", lazy="joined")
    order = relationship("Order", lazy="joined")