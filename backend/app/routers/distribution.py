import uuid

from fastapi import APIRouter, Depends, HTTPException

from app.core.db import get_one
from app.core.supabase import supabase
from app.dependencies.auth import require_role
from app.schemas.food import DistributeRequest
from app.utils.time import utcnow_iso

router = APIRouter(tags=["distribution"])


@router.post("/claims/{claim_id}/distribute")
def distribute_food(
    claim_id: uuid.UUID,
    payload: DistributeRequest,
    current_user=Depends(require_role("ngo")),
):
    claim = get_one("claims", claim_id)
    if not claim:
        raise HTTPException(404, "Claim not found")
    if claim["ngo_id"] != current_user["user_id"]:
        raise HTTPException(403, "Not your claim")
    if claim["status"] != "PICKED":
        raise HTTPException(400, "Food not ready for distribution")

    supabase.table("claims").update(
        {
            "status": "DISTRIBUTED",
            "distributed_at": utcnow_iso(),
            "people_served": payload.people_served,
            "distribution_location": payload.location,
            "impact_note": payload.impact_note,
        }
    ).eq("id", claim["id"]).execute()
    supabase.table("food_posts").update({"status": "CLOSED"}).eq(
        "id", claim["food_post_id"]
    ).execute()
    return {"message": "Food distributed successfully"}
