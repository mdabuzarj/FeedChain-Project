from typing import Optional

from pydantic import BaseModel, Field


class CreateFoodPostRequest(BaseModel):
    food_type: str = Field(..., min_length=1, max_length=200)
    quantity: str = Field(..., min_length=1, max_length=100)
    expiry_time: str  # ISO datetime
    pickup_lat: Optional[float] = Field(None, ge=-90, le=90)
    pickup_lng: Optional[float] = Field(None, ge=-180, le=180)


class DistributeRequest(BaseModel):
    people_served: int = Field(..., ge=1, le=100000)
    location: Optional[str] = Field(None, max_length=500)
    impact_note: Optional[str] = Field(None, max_length=1000)


class VerifyPickupRequest(BaseModel):
    otp: str = Field(..., min_length=4, max_length=10)
