from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

PhoneNumber = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^\d{10}$"),
]


# --- Auth ---
class OTPRequest(BaseModel):
    phone_number: PhoneNumber
    action: Literal["send", "verify", "refresh"]
    otp: str | None = None


class OTPSendResponse(BaseModel):
    message: str
    expires_in: int


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=1)


# --- Societies ---
class SocietyCreate(BaseModel):
    name: str = Field(..., min_length=1)
    address: str = ""
    city: str = ""
    state: str = ""
    country: str = ""
    pincode: str = ""


class SocietyResponse(BaseModel):
    society_id: str
    name: str
    address: str
    city: str
    state: str
    country: str
    pincode: str
    created_at: datetime
    updated_at: datetime


# --- Users / Residents ---
class ResidentCreate(BaseModel):
    name: str = Field(..., min_length=1)
    phone_number: PhoneNumber
    flat_no: str = Field(..., min_length=1)
    wing_no: str = Field(..., min_length=1)


class ResidentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    phone_number: PhoneNumber | None = None
    flat_no: str | None = Field(default=None, min_length=1)
    wing_no: str | None = Field(default=None, min_length=1)


class UserResponse(BaseModel):
    id: str
    name: str
    phone_number: str
    is_phone_number_verified: bool
    role: Literal["admin", "secretary", "resident"]
    flat_no: str
    wing_no: str
    gov_wings: list[str] = Field(default_factory=list)
    society_id: str | None
    society_name: str | None = None
    created_at: datetime
    updated_at: datetime


# --- Announcements ---
class AnnouncementCreate(BaseModel):
    text: str = Field(..., min_length=1)


class AnnouncementUpdate(BaseModel):
    text: str = Field(..., min_length=1)


class AnnouncementResponse(BaseModel):
    id: str
    text: str
    society_id: str
    created_by: str
    created_at: datetime
    updated_at: datetime


# --- Complaints ---
class ComplaintCreate(BaseModel):
    text: str = Field(..., min_length=1)


class ComplaintUpdate(BaseModel):
    text: str = Field(..., min_length=1)


class ComplaintStatusUpdate(BaseModel):
    status: Literal["pending", "resolved"]


class ComplaintResponse(BaseModel):
    id: str
    text: str
    created_by: str
    status: Literal["pending", "resolved"]
    society_id: str
    created_at: datetime
    updated_at: datetime
