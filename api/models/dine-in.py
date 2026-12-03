from collections import Counter
from datetime import datetime, timedelta, timezone
from enum import Enum
import json
from pathlib import Path
import re
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, field_validator

app = FastAPI(
    title="Restaurant Management & Ordering API (Staff + Customer)",
    version="2.9.0",
    swagger_ui_parameters={"tryItOutEnabled": True},
)
DATA_FILE = Path("restaurant_data.json")

COMPLAINT_KEYWORDS = {
    "cold", "salty", "bland", "small", "late",
    "burnt", "raw", "warm", "expensive", "soggy", "slow", "dry"
}


# ==========================================
# 1. SHARED DATA STORE HELPER
# ==========================================

def format_readable_dt(iso_str: Optional[str]) -> Optional[str]:
    if not iso_str:
        return None
    dt = datetime.fromisoformat(iso_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def is_promo_expired(record: dict) -> bool:
    exp_str = record.get("expires_at")
    if not exp_str:
        return False
    exp = datetime.fromisoformat(exp_str)
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) > exp


def load_data() -> dict:
    now = datetime.now(timezone.utc)
    default_exp = now + timedelta(days=10)

    if not DATA_FILE.exists():
        initial = {
            "dishes": [
                {"id": 1, "name": "Truffle Burger", "price": 16.50, "order_count": 120},
                {"id": 2, "name": "Spicy Tuna Roll", "price": 14.00, "order_count": 15},
                {"id": 3, "name": "Vegan Pasta", "price": 15.00, "order_count": 8},
            ],
            "reviews": [
                {"id": 1, "dish_id": 2, "rating": 2, "comment": "Fish tasted warm and portion was too small.", "created_at": now.isoformat()},
                {"id": 2, "dish_id": 2, "rating": 1, "comment": "Arrived cold and overly salty.", "created_at": now.isoformat()},
                {"id": 3, "dish_id": 3, "rating": 2, "comment": "Sauce was bland and pasta was cold.", "created_at": now.isoformat()},
                {"id": 4, "dish_id": 1, "rating": 5, "comment": "Juicy, hot, and great portion size!", "created_at": now.isoformat()},
            ],
            "promos": {
                "SAVE20": {
                    "code": "SAVE20",
                    "discount_percent": 20.0,
                    "valid_from": now.isoformat(),
                    "expires_at": default_exp.isoformat(),
                    "valid_date": format_readable_dt(now.isoformat()),
                    "expire_date": format_readable_dt(default_exp.isoformat()),
                    "when_to_use": f"Valid from {format_readable_dt(now.isoformat())} until {format_readable_dt(default_exp.isoformat())}",
                    "days_until_expiration": 10.0,
                    "times_used": 0,
                    "is_active": True,
                }
            },
            "orders": [],
        }
        save_data(initial)
        return initial

    data = json.loads(DATA_FILE.read_text())

    # Ensure existing SAVE20 and active promos have a full 10-day window instead of expiring today
    changed = False
    for code, promo in data.get("promos", {}).items():
        promo.pop("is_used", None)
        promo.pop("used_at", None)
        exp_str = promo.get("expires_at")
        exp = datetime.fromisoformat(exp_str) if exp_str else None
        if exp and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)

        if not exp or exp.date() <= now.date():
            new_exp = now + timedelta(days=10)
            promo["valid_from"] = now.isoformat()
            promo["expires_at"] = new_exp.isoformat()
            promo["valid_date"] = format_readable_dt(now.isoformat())
            promo["expire_date"] = format_readable_dt(new_exp.isoformat())
            promo["when_to_use"] = f"Valid from {promo['valid_date']} until {promo['expire_date']}"
            promo["days_until_expiration"] = 10.0
            promo["is_active"] = True
            changed = True

    if changed:
        save_data(data)

    return data


def save_data(data: dict) -> None:
    DATA_FILE.write_text(json.dumps(data, indent=2))


# ==========================================
# 2. PYDANTIC MODELS (STAFF & CUSTOMER)
# ==========================================

class PromoCreate(BaseModel):
    code: str = Field(..., min_length=3, max_length=20, json_schema_extra={"example": "SAVE20"})
    discount_percent: float = Field(..., gt=0, le=100, json_schema_extra={"example": 20})
    expires_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc) + timedelta(days=10),
        description="Defaults to 10 days from creation (must be a future date, not today).",
    )
    is_active: bool = True

    @field_validator("expires_at")
    @classmethod
    def ensure_future_date_not_today(cls, value: datetime) -> datetime:
        now = datetime.now(timezone.utc)
        exp = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        if exp.date() <= now.date():
            raise ValueError("Expiration date cannot be today or in the past. Choose a future date (defaults to 10 days from now).")
        return exp


class PromoUpdate(BaseModel):
    discount_percent: Optional[float] = Field(None, gt=0, le=100, json_schema_extra={"example": 25})
    expires_at: Optional[datetime] = None
    is_active: Optional[bool] = None

    @field_validator("expires_at")
    @classmethod
    def ensure_future_date_not_today(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is None:
            return None
        now = datetime.now(timezone.utc)
        exp = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        if exp.date() <= now.date():
            raise ValueError("Expiration date cannot be today or in the past. Choose a future date.")
        return exp


class OrderPreference(str, Enum):
    DINE_IN = "dine_in"
    TAKEOUT = "takeout"
    DELIVERY = "delivery"


class OrderItemsBody(BaseModel):
    dish_ids: List[int] = Field(..., min_length=1, json_schema_extra={"example": [1, 3]})
    special_instructions: Optional[str] = Field(None, json_schema_extra={"example": "Extra napkins"})


class CustomerReviewCreate(BaseModel):
    dish_id: int = Field(..., json_schema_extra={"example": 2})
    rating: int = Field(..., ge=1, le=5, json_schema_extra={"example": 2})
    comment: str = Field(..., min_length=2, json_schema_extra={"example": "Arrived cold and portion was small."})


# ==========================================
# 3. ROOT REDIRECT TO SWAGGER DOCS
# ==========================================

@app.get("/", include_in_schema=False)
def root_to_docs():
    return RedirectResponse(url="/docs")


# ==========================================
# 4. STAFF ENDPOINTS
# ==========================================

@app.get("/staff/orders", tags=["Staff - View Dine-In / Takeout / Delivery Orders"])
def view_customer_orders(
    order_preference: Optional[OrderPreference] = Query(
        None, description="Filter by dine_in, takeout, or delivery (leave empty for all)"
    )
):
    """
    Shows staff all customer orders and clearly identifies whether each customer
    chose dine_in (with table number), takeout (with pickup time), or delivery (with address).
    """
    data = load_data()
    all_orders = data["orders"]
    counts = Counter(o["order_preference"] for o in all_orders)

    filtered = (
        [o for o in all_orders if o["order_preference"] == order_preference.value]
        if order_preference
        else all_orders
    )

    return {
        "order_summary": {
            "dine_in": counts["dine_in"],
            "takeout": counts["takeout"],
            "delivery": counts["delivery"],
        },
        "total_orders": len(filtered),
        "orders": filtered,
    }


@app.get("/staff/reviews", tags=["Staff - Customer Reviews & Dissatisfaction"])
def view_all_customer_reviews(
    dish_id: Optional[int] = Query(
        None, description="Filter by dish ID (1=Truffle Burger, 2=Spicy Tuna Roll, 3=Vegan Pasta)"
    ),
    complaints_only: bool = Query(
        False, description="Set true to show only negative reviews (rating <= 3)"
    ),
):
    """
    Shows all customer reviews with dish names, ratings, comments,
    and the detected dissatisfaction reasons for each review.
    """
    data = load_data()
    dish_map = {d["id"]: d["name"] for d in data["dishes"]}

    detailed_reviews = []
    for r in data["reviews"]:
        if dish_id is not None and r["dish_id"] != dish_id:
            continue
        if complaints_only and r["rating"] > 3:
            continue

        words = set(re.findall(r"\b\w+\b", r["comment"].lower()))
        detected_reasons = sorted(words.intersection(COMPLAINT_KEYWORDS))

        detailed_reviews.append({
            "review_id": r["id"],
            "dish_id": r["dish_id"],
            "dish_name": dish_map.get(r["dish_id"], "Unknown Dish"),
            "rating": r["rating"],
            "status": "Dissatisfied" if r["rating"] <= 3 else "Satisfied",
            "comment": r["comment"],
            "dissatisfaction_reasons": detected_reasons if r["rating"] <= 3 else [],
            "created_at": r["created_at"],
        })

    return {
        "total_reviews": len(detailed_reviews),
        "reviews": detailed_reviews,
    }


@app.get("/staff/analytics/dissatisfaction", tags=["Staff - Customer Reviews & Dissatisfaction"])
def analyze_dish_performance(max_rating: float = 3.0, max_orders: int = 20):
    """
    Identifies less popular dishes and dishes with complaints,
    and summarizes all customer dissatisfaction reasons overall and per dish.
    """
    data = load_data()
    overall_reasons = Counter()
    report = []

    for dish in data["dishes"]:
        dish_reviews = [r for r in data["reviews"] if r["dish_id"] == dish["id"]]
        avg_rating = (
            round(sum(r["rating"] for r in dish_reviews) / len(dish_reviews), 2)
            if dish_reviews else None
        )

        negative_reviews = [r for r in dish_reviews if r["rating"] <= 3]
        reason_counter = Counter()
        for r in negative_reviews:
            words = set(re.findall(r"\b\w+\b", r["comment"].lower()))
            matched = words.intersection(COMPLAINT_KEYWORDS)
            reason_counter.update(matched)
            overall_reasons.update(matched)

        is_less_popular = dish["order_count"] <= max_orders
        has_complaints = (avg_rating is not None and avg_rating <= max_rating) or len(negative_reviews) > 0

        if is_less_popular or has_complaints:
            report.append({
                "dish_id": dish["id"],
                "dish_name": dish["name"],
                "order_count": dish["order_count"],
                "average_rating": avg_rating,
                "total_reviews": len(dish_reviews),
                "complaint_count": len(negative_reviews),
                "issues_detected": {
                    "less_popular": is_less_popular,
                    "has_customer_complaints": has_complaints,
                },
                "dissatisfaction_reasons": dict(reason_counter.most_common()),
                "customer_complaints": [
                    {
                        "review_id": r["id"],
                        "rating": r["rating"],
                        "comment": r["comment"],
                    }
                    for r in negative_reviews
                ],
            })

    return {
        "overall_dissatisfaction_reasons": dict(overall_reasons.most_common()),
        "flagged_dishes": report,
    }


@app.post("/staff/promos", status_code=status.HTTP_201_CREATED, tags=["Staff - Promo Management"])
def create_promo_code(promo: PromoCreate):
    """Create a multi-use promotional code valid for 10 days (unless a custom future expires_at is passed)."""
    data = load_data()
    code_upper = promo.code.strip().upper()

    if code_upper in data["promos"]:
        raise HTTPException(status_code=400, detail="Promo code already exists.")

    now = datetime.now(timezone.utc)
    exp = promo.expires_at if promo.expires_at.tzinfo else promo.expires_at.replace(tzinfo=timezone.utc)
    days_valid = round((exp - now).total_seconds() / 86400, 1)

    valid_readable = format_readable_dt(now.isoformat())
    expire_readable = format_readable_dt(exp.isoformat())

    record = {
        "code": code_upper,
        "discount_percent": promo.discount_percent,
        "valid_from": now.isoformat(),
        "expires_at": exp.isoformat(),
        "valid_date": valid_readable,
        "expire_date": expire_readable,
        "when_to_use": f"Valid from {valid_readable} until {expire_readable}",
        "days_until_expiration": days_valid,
        "times_used": 0,
        "is_active": promo.is_active,
    }
    data["promos"][code_upper] = record
    save_data(data)
    return {
        "message": f"Promo code '{code_upper}' created (valid for {days_valid} days). {record['when_to_use']}.",
        "promo": record,
    }


@app.get("/staff/promos", tags=["Staff - Promo Management"])
def list_promo_codes():
    """List all promotional codes with their valid dates, expiration dates, and live status."""
    data = load_data()
    now = datetime.now(timezone.utc)
    result = []

    for record in data["promos"].values():
        valid_from = record.get("valid_from")
        exp_str = record.get("expires_at")
        exp = datetime.fromisoformat(exp_str) if exp_str else None
        if exp and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)

        valid_readable = format_readable_dt(valid_from)
        expire_readable = format_readable_dt(exp_str)
        remaining_days = round((exp - now).total_seconds() / 86400, 2) if (exp and exp > now) else 0.0

        result.append({
            **record,
            "valid_date": valid_readable,
            "expire_date": expire_readable,
            "when_to_use": f"Valid from {valid_readable} until {expire_readable}",
            "remaining_days": remaining_days,
            "is_expired": is_promo_expired(record),
        })
    return result


@app.patch("/staff/promos/{code}", tags=["Staff - Promo Management"])
def update_promo_code(code: str, updates: PromoUpdate):
    """Update discount percentage, expiration date, or active status of a promo code."""
    data = load_data()
    code_upper = code.strip().upper()

    if code_upper not in data["promos"]:
        raise HTTPException(status_code=404, detail="Promo code not found.")

    record = data["promos"][code_upper]
    if updates.discount_percent is not None:
        record["discount_percent"] = updates.discount_percent
    if updates.expires_at is not None:
        exp = updates.expires_at if updates.expires_at.tzinfo else updates.expires_at.replace(tzinfo=timezone.utc)
        record["expires_at"] = exp.isoformat()
        record["expire_date"] = format_readable_dt(exp.isoformat())
        record["when_to_use"] = f"Valid from {record.get('valid_date')} until {record['expire_date']}"
    if updates.is_active is not None:
        record["is_active"] = updates.is_active

    save_data(data)
    return {"message": "Promo code updated", "promo": record}


@app.delete("/staff/promos/{code}", tags=["Staff - Promo Management"])
def delete_promo_code(code: str):
    """Delete a promotional code."""
    data = load_data()
    code_upper = code.strip().upper()

    if code_upper not in data["promos"]:
        raise HTTPException(status_code=404, detail="Promo code not found.")

    del data["promos"][code_upper]
    save_data(data)
    return {"message": f"Promo code '{code_upper}' deleted."}


# ==========================================
# 5. CUSTOMER ENDPOINTS
# ==========================================

@app.get("/customer/menu", tags=["Customer - Menu & Ordering Options"])
def view_menu_and_order_options():
    """View supported ordering types ('dine_in', 'takeout', 'delivery'), menu items, and active promos with dates."""
    data = load_data()
    active_promos = []
    for p in data["promos"].values():
        if p.get("is_active") and not is_promo_expired(p):
            valid_readable = format_readable_dt(p.get("valid_from"))
            expire_readable = format_readable_dt(p.get("expires_at"))
            active_promos.append({
                "code": p["code"],
                "discount_percent": p["discount_percent"],
                "valid_date": valid_readable,
                "expire_date": expire_readable,
                "when_to_use": f"Use between {valid_readable} and {expire_readable}",
            })
    return {
        "supported_order_preferences": [
            {"type": "dine_in", "required_field": "table_number"},
            {"type": "takeout", "optional_field": "preferred_pickup_time"},
            {"type": "delivery", "required_field": "delivery_address"},
        ],
        "active_promos": active_promos,
        "menu": data["dishes"],
    }


@app.post("/customer/orders", status_code=status.HTTP_201_CREATED, tags=["Customer - Ordering"])
def create_customer_order(
    customer_name: str = Query("Jordan", min_length=1, description="Customer name"),
    order_preference: OrderPreference = Query(
        OrderPreference.DINE_IN,
        description="Choose dine_in, takeout, or delivery from the dropdown",
    ),
    table_number: Optional[int] = Query(None, ge=1, description="Required if order_preference is dine_in (e.g. 5)"),
    preferred_pickup_time: Optional[str] = Query(None, description="Used if order_preference is takeout (e.g. 6:30 PM)"),
    delivery_address: Optional[str] = Query(None, description="Required if order_preference is delivery"),
    promo_code: Optional[str] = Query(None, description="Optional promo code (e.g. SAVE20)"),
    items: OrderItemsBody = ...,
):
    """
    Place an order with dine_in, takeout, or delivery preference.
    Applies valid promo codes anytime between their valid_date and expire_date.
    """
    if order_preference == OrderPreference.DINE_IN and table_number is None:
        raise HTTPException(
            status_code=422,
            detail="Please enter a table_number when choosing 'dine_in'.",
        )
    if order_preference == OrderPreference.DELIVERY and not (delivery_address and delivery_address.strip()):
        raise HTTPException(
            status_code=422,
            detail="Please enter a delivery_address when choosing 'delivery'.",
        )

    data = load_data()
    dish_map = {d["id"]: d for d in data["dishes"]}

    subtotal = 0.0
    ordered_items = []
    for d_id in items.dish_ids:
        if d_id not in dish_map:
            raise HTTPException(status_code=404, detail=f"Dish ID {d_id} does not exist.")
        dish = dish_map[d_id]
        subtotal += dish["price"]
        dish["order_count"] += 1
        ordered_items.append(dish["name"])

    discount = 0.0
    applied_promo_details = None
    if promo_code and promo_code.strip():
        code_upper = promo_code.strip().upper()
        promo = data["promos"].get(code_upper)

        if not promo:
            raise HTTPException(status_code=400, detail="Invalid promo code.")
        if not promo["is_active"]:
            raise HTTPException(status_code=400, detail="This promo code is inactive.")
        if is_promo_expired(promo):
            raise HTTPException(
                status_code=400,
                detail=f"This promo code expired on {format_readable_dt(promo.get('expires_at'))}.",
            )

        discount = round(subtotal * (promo["discount_percent"] / 100), 2)
        promo["times_used"] = promo.get("times_used", 0) + 1

        valid_readable = format_readable_dt(promo.get("valid_from"))
        expire_readable = format_readable_dt(promo.get("expires_at"))

        applied_promo_details = {
            "code": code_upper,
            "discount_percent": promo["discount_percent"],
            "valid_date": valid_readable,
            "expire_date": expire_readable,
            "when_to_use": f"Valid from {valid_readable} until {expire_readable}",
            "times_used_total": promo["times_used"],
        }

    order_receipt = {
        "order_id": len(data["orders"]) + 1,
        "customer_name": customer_name,
        "order_preference": order_preference.value,
        "table_number": table_number if order_preference == OrderPreference.DINE_IN else None,
        "preferred_pickup_time": preferred_pickup_time if order_preference == OrderPreference.TAKEOUT else None,
        "delivery_address": delivery_address.strip() if order_preference == OrderPreference.DELIVERY else None,
        "special_instructions": items.special_instructions,
        "items": ordered_items,
        "subtotal": round(subtotal, 2),
        "promo_details": applied_promo_details,
        "discount": discount,
        "total_paid": round(subtotal - discount, 2),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    data["orders"].append(order_receipt)
    save_data(data)
    return order_receipt


@app.post("/customer/reviews", status_code=status.HTTP_201_CREATED, tags=["Customer - Reviews"])
def leave_dish_review(review: CustomerReviewCreate):
    """Submit a rating and comment for a dish."""
    data = load_data()
    if not any(d["id"] == review.dish_id for d in data["dishes"]):
        raise HTTPException(status_code=404, detail="Dish not found.")

    new_review = {
        "id": len(data["reviews"]) + 1,
        "dish_id": review.dish_id,
        "rating": review.rating,
        "comment": review.comment,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    data["reviews"].append(new_review)
    save_data(data)
    return {"message": "Thank you for your feedback!", "review": new_review}
