import uuid

from fastapi import APIRouter, Depends, HTTPException

from app.core.db import get_one
from app.core.supabase import supabase
from app.dependencies.auth import require_role

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/overview")
def admin_overview(current_user=Depends(require_role("admin"))):
    return {
        "food_posts": supabase.table("food_posts").select("*").order("created_at", desc=True).execute().data,
        "claims": supabase.table("claims").select("*").order("claimed_at", desc=True).execute().data,
    }


@router.get("/ngos")
def list_ngos(current_user=Depends(require_role("admin"))):
    rows = (
        supabase.table("users")
        .select("id, email, org_name, verified, created_at")
        .eq("role", "ngo")
        .order("created_at", desc=True)
        .execute()
        .data
    )
    return rows


@router.post("/ngos/{user_id}/verify")
def verify_ngo(user_id: uuid.UUID, current_user=Depends(require_role("admin"))):
    ngo = get_one("users", user_id)
    if not ngo or ngo["role"] != "ngo":
        raise HTTPException(404, "NGO not found")
    supabase.table("users").update({"verified": True}).eq("id", str(user_id)).execute()
    return {"message": "NGO verified"}
