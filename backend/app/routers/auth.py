import uuid

from fastapi import APIRouter, Depends, HTTPException

from app.core import config
from app.core.db import get_one, is_conflict
from app.core.security import create_access_token, hash_password, verify_password
from app.core.supabase import supabase
from app.dependencies.auth import get_current_user
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse)
def register(payload: RegisterRequest):
    """Create a donor or NGO account. NGOs must be approved by an admin before claiming food."""
    user_id = str(uuid.uuid4())
    email = payload.email.strip().lower()
    verified = payload.role != "ngo"  # donors are active immediately
    try:
        supabase.table("users").insert(
            {
                "id": user_id,
                "email": email,
                "role": payload.role,
                "org_name": payload.org_name,
                "password_hash": hash_password(payload.password),
                "verified": verified,
            }
        ).execute()
    except Exception as e:
        if is_conflict(e):
            raise HTTPException(400, "Email already registered")
        raise HTTPException(500, "Could not create user")
    msg = (
        "Account created. An admin must approve your NGO before you can claim food."
        if not verified
        else "Account created. You can now sign in."
    )
    return RegisterResponse(
        message=msg, user_id=user_id, email=email, role=payload.role, verified=verified
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest):
    if payload.email and payload.password is not None:
        row = get_one("users", payload.email.strip().lower(), column="email")
        stored = row.get("password_hash") if row else None
        if not row or not stored or not verify_password(payload.password, stored):
            raise HTTPException(401, "Invalid email or password")
        token = create_access_token({"sub": row["id"], "role": row["role"]})
        return TokenResponse(
            access_token=token,
            user_id=row["id"],
            role=row["role"],
            verified=bool(row.get("verified")),
        )

    # Role-only demo login: disabled unless explicitly enabled (local demos only).
    if not config.ALLOW_DEMO_LOGIN:
        raise HTTPException(403, "Demo login is disabled. Sign in with email and password.")
    if not payload.role:
        raise HTTPException(400, "Provide email + password")
    user_id = str(uuid.uuid4())
    supabase.table("users").insert(
        {
            "id": user_id,
            "email": f"demo-{user_id}@feedchain.local",
            "role": payload.role,
            "verified": True,
        }
    ).execute()
    token = create_access_token({"sub": user_id, "role": payload.role})
    return TokenResponse(
        access_token=token, user_id=user_id, role=payload.role, verified=True
    )


@router.get("/me")
def me(current_user=Depends(get_current_user)):
    row = get_one("users", current_user["user_id"])
    if not row:
        raise HTTPException(401, "User no longer exists")
    return {
        "user_id": row["id"],
        "role": row["role"],
        "email": row.get("email"),
        "verified": bool(row.get("verified")),
    }
