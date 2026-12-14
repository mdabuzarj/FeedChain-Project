import hmac
import secrets
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException

from app.core import config
from app.core.db import get_one, is_conflict
from app.core.supabase import supabase
from app.dependencies.auth import require_role
from app.schemas.food import VerifyPickupRequest
from app.utils.time import parse_iso, utcnow, utcnow_iso

router = APIRouter(tags=["claims"])


def _own_claim(claim_id: uuid.UUID, user_id: str) -> dict:
    """Fetch a claim and make sure it belongs to this NGO."""
    claim = get_one("claims", claim_id)
    if not claim:
        raise HTTPException(404, "Claim not found")
    if claim["ngo_id"] != user_id:
        raise HTTPException(403, "Not your claim")
    return claim


def _latest_verification(claim_id: str):
    rows = (
        supabase.table("pickup_verification")
        .select("*")
        .eq("claim_id", claim_id)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
        .data
    )
    return rows[0] if rows else None


@router.post("/food-posts/{post_id}/claim")
def claim_food(post_id: uuid.UUID, current_user=Depends(require_role("ngo"))):
    ngo = get_one("users", current_user["user_id"])
    if not ngo or not ngo.get("verified"):
        raise HTTPException(403, "Your NGO has not been verified by an admin yet")

    food = get_one("food_posts", post_id)
    if not food:
        raise HTTPException(404, "Food post not found")
    if food["status"] != "POSTED":
        raise HTTPException(409, "Food already claimed or unavailable")
    if parse_iso(food["expiry_time"]) <= utcnow():
        raise HTTPException(400, "Food has expired")

    # The partial unique index on claims(food_post_id) is the real lock:
    # if two NGOs race, exactly one insert succeeds.
    try:
        claim = (
            supabase.table("claims")
            .insert(
                {
                    "food_post_id": str(post_id),
                    "ngo_id": current_user["user_id"],
                    "status": "CLAIMED",
                    "claimed_at": utcnow_iso(),
                }
            )
            .execute()
            .data[0]
        )
    except Exception as e:
        if is_conflict(e):
            raise HTTPException(409, "Food already claimed by another NGO")
        raise HTTPException(500, "Could not create claim")

    supabase.table("food_posts").update({"status": "CLAIMED"}).eq(
        "id", str(post_id)
    ).execute()
    return {"message": "Food successfully claimed", "claim_id": claim["id"]}


@router.get("/claims/my")
def my_claims(current_user=Depends(require_role("ngo"))):
    return (
        supabase.table("claims")
        .select("*, food_posts(*)")
        .eq("ngo_id", current_user["user_id"])
        .order("claimed_at", desc=True)
        .execute()
        .data
    )


@router.get("/claims/for-donor")
def claims_for_donor(current_user=Depends(require_role("donor"))):
    """Claims on the donor's posts. While a pickup is pending, includes the OTP
    the donor reads out to the NGO volunteer at handover."""
    posts = (
        supabase.table("food_posts")
        .select("id")
        .eq("donor_id", current_user["user_id"])
        .execute()
        .data
    )
    ids = [p["id"] for p in posts]
    if not ids:
        return []
    claims = (
        supabase.table("claims")
        .select("*, food_posts(*)")
        .in_("food_post_id", ids)
        .neq("status", "CANCELLED")
        .order("claimed_at", desc=True)
        .execute()
        .data
    )
    for c in claims:
        c["pickup_otp"] = None
        if c["status"] == "CLAIMED":
            v = _latest_verification(c["id"])
            if v and not v["verified"] and parse_iso(v["expires_at"]) > utcnow():
                c["pickup_otp"] = v["otp_code"]
    return claims


@router.post("/claims/{claim_id}/cancel")
def cancel_claim(claim_id: uuid.UUID, current_user=Depends(require_role("ngo"))):
    claim = _own_claim(claim_id, current_user["user_id"])
    if claim["status"] != "CLAIMED":
        raise HTTPException(400, "Cannot cancel after pickup")

    supabase.table("claims").update({"status": "CANCELLED"}).eq(
        "id", claim["id"]
    ).execute()
    supabase.table("food_posts").update({"status": "POSTED"}).eq(
        "id", claim["food_post_id"]
    ).execute()
    return {"message": "Claim cancelled"}


@router.post("/claims/{claim_id}/pickup")
def pickup_food(claim_id: uuid.UUID, current_user=Depends(require_role("ngo"))):
    """Start pickup: generates a one-time code the donor can see. The NGO must
    collect it from the donor in person and submit it to /verify."""
    claim = _own_claim(claim_id, current_user["user_id"])
    if claim["status"] != "CLAIMED":
        raise HTTPException(400, "Invalid claim state")

    existing = _latest_verification(claim["id"])
    if existing and not existing["verified"] and parse_iso(existing["expires_at"]) > utcnow():
        body = {"message": "Pickup already initiated. Ask the donor for the code."}
        if config.ALLOW_DEMO_LOGIN:
            body["otp_for_demo"] = existing["otp_code"]
        return body

    otp = f"{secrets.randbelow(900000) + 100000}"
    supabase.table("pickup_verification").insert(
        {
            "claim_id": claim["id"],
            "method": "OTP",
            "otp_code": otp,
            "expires_at": (utcnow() + timedelta(minutes=config.OTP_TTL_MINUTES)).isoformat(),
            "attempts": 0,
            "verified": False,
        }
    ).execute()

    body = {"message": "Pickup initiated. Ask the donor for the 6-digit code."}
    if config.ALLOW_DEMO_LOGIN:
        body["otp_for_demo"] = otp
    return body


@router.post("/claims/{claim_id}/verify")
def verify_pickup(
    claim_id: uuid.UUID,
    payload: VerifyPickupRequest,
    current_user=Depends(require_role("ngo")),
):
    claim = _own_claim(claim_id, current_user["user_id"])
    if claim["status"] != "CLAIMED":
        raise HTTPException(400, "Invalid claim state")

    v = _latest_verification(claim["id"])
    if not v or v["verified"]:
        raise HTTPException(404, "No pending pickup verification. Start pickup first.")
    if parse_iso(v["expires_at"]) <= utcnow():
        raise HTTPException(400, "OTP expired. Start pickup again to get a new code.")
    if v["attempts"] >= config.OTP_MAX_ATTEMPTS:
        raise HTTPException(429, "Too many wrong attempts. Start pickup again.")

    if not hmac.compare_digest(str(v["otp_code"]), payload.otp.strip()):
        supabase.table("pickup_verification").update(
            {"attempts": v["attempts"] + 1}
        ).eq("id", v["id"]).execute()
        raise HTTPException(400, "Invalid OTP")

    now = utcnow_iso()
    supabase.table("pickup_verification").update(
        {"verified": True, "verified_at": now}
    ).eq("id", v["id"]).execute()
    supabase.table("claims").update({"status": "PICKED", "picked_at": now}).eq(
        "id", claim["id"]
    ).execute()
    supabase.table("food_posts").update({"status": "PICKED"}).eq(
        "id", claim["food_post_id"]
    ).execute()
    return {"message": "Pickup verified, food picked"}
