from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..controllers.customer_features_controller import apply_promo_to_order
from ..dependencies.database import get_db
from ..schemas.customer_features import ApplyPromoRequest, ApplyPromoResponse

# =====================================================================
# PRESENTATION SECTION [AJ - Promo Router]: Apply Promo Code Endpoint
# Talking point: Accepts a promo code for a target order_id and returns
# the discounted order total.
# =====================================================================
router = APIRouter(
    prefix="/orders",
    tags=["Promotions - Customer (AJ)"],
)


@router.post("/{order_id}/promo", response_model=ApplyPromoResponse)
def apply_promotional_code(
    order_id: int,
    payload: ApplyPromoRequest,
    db: Session = Depends(get_db),
) -> ApplyPromoResponse:
    return apply_promo_to_order(db=db, order_id=order_id, code=payload.code)