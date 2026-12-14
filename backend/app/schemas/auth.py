from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """Real login: email + password. Demo login (role only) must be enabled by env flag."""

    role: Optional[str] = Field(None, pattern="^(donor|ngo|admin)$")
    email: Optional[str] = None
    password: Optional[str] = None


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    # Admins cannot self-register; they are created with scripts/create_admin.py
    role: str = Field(..., pattern="^(donor|ngo)$")
    org_name: Optional[str] = Field(None, max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    role: str
    verified: bool = True


class RegisterResponse(BaseModel):
    message: str
    user_id: str
    email: str
    role: str
    verified: bool
