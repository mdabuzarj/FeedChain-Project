import uuid

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.db import get_one
from app.core.supabase import supabase
from app.dependencies.auth import get_current_user, require_role
from app.schemas.food import CreateFoodPostRequest
from app.utils.geo import haversine_km
from app.utils.time import parse_iso, utcnow, utcnow_iso

router = APIRouter(prefix="/food-posts", tags=["food-posts"])


@router.post("")
def create_food_post(
    payload: CreateFoodPostRequest, current_user=Depends(require_role("donor"))
):
    try:
        expiry = parse_iso(payload.expiry_time)
    except ValueError:
        raise HTTPException(400, "Invalid expiry_time format")
    if expiry <= utcnow():
        raise HTTPException(400, "Expiry time must be in the future")

    row = {
        "donor_id": current_user["user_id"],
        "food_type": payload.food_type.strip(),
        "quantity": payload.quantity.strip(),
        "expiry_time": expiry.isoformat(),
        "pickup_lat": payload.pickup_lat,
        "pickup_lng": payload.pickup_lng,
        "status": "POSTED",
    }
    return supabase.table("food_posts").insert(row).execute().data[0]


@router.get("/my")
def my_food_posts(current_user=Depends(require_role("donor"))):
    return (
        supabase.table("food_posts")
        .select("*")
        .eq("donor_id", current_user["user_id"])
        .order("created_at", desc=True)
        .execute()
        .data
    )


# Must be declared before /{post_id}
@router.get("/nearby")
def nearby_food(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(25, gt=0, le=500),
    current_user=Depends(require_role("ngo")),
):
    """Open, unexpired food posts within `radius_km`, nearest first.
    Posts with no coordinates are listed last (distance_km = null)."""
    posts = (
        supabase.table("food_posts")
        .select("*")
        .eq("status", "POSTED")
        .gt("expiry_time", utcnow_iso())
        .execute()
        .data
    )
    located, unlocated = [], []
    for p in posts:
        if p.get("pickup_lat") is None or p.get("pickup_lng") is None:
            unlocated.append({**p, "distance_km": None})
            continue
        d = haversine_km(lat, lng, p["pickup_lat"], p["pickup_lng"])
        if d <= radius_km:
            located.append({**p, "distance_km": round(d, 2)})
    located.sort(key=lambda p: p["distance_km"])
    return located + unlocated


@router.get("/{post_id}")
def get_food_post(post_id: uuid.UUID, current_user=Depends(get_current_user)):
    post = get_one("food_posts", post_id)
    if not post:
        raise HTTPException(404, "Food post not found")
    return post
