from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StrictInt, StringConstraints, model_validator

PhoneNumber = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^\d{10}$"),
]

NonBlankStr = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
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


class LogoutRequest(BaseModel):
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
class UserSelfUpdate(BaseModel):
    name: NonBlankStr


class ResidentCreate(BaseModel):
    name: str = Field(..., min_length=1)
    phone_number: PhoneNumber
    flat_no: str = Field(..., min_length=1)
    wing_no: str = Field(..., min_length=1)
    building: str | None = None


class ResidentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    phone_number: PhoneNumber | None = None
    flat_no: str | None = Field(default=None, min_length=1)
    wing_no: str | None = Field(default=None, min_length=1)
    building: str | None = None


class UserResponse(BaseModel):
    id: str
    name: str
    phone_number: str
    is_phone_number_verified: bool
    role: Literal["admin", "secretary", "resident"]
    flat_no: str
    wing_no: str
    building: str | None = None
    gov_wings: list[str] = Field(default_factory=list)
    society_id: str | None
    society_name: str | None = None
    created_at: datetime
    updated_at: datetime


class ResidentPageResponse(BaseModel):
    items: list[UserResponse]
    next_cursor: str | None = None


# --- Announcements ---
class AnnouncementCreate(BaseModel):
    title: NonBlankStr | None = None
    message: NonBlankStr | None = None
    pinned: bool = False
    text: NonBlankStr | None = None

    @model_validator(mode="after")
    def validate_content(self) -> "AnnouncementCreate":
        has_native = self.title is not None and self.message is not None
        has_text = self.text is not None
        if not has_native and not has_text:
            raise ValueError("Provide either title and message, or text")
        return self


class AnnouncementUpdate(BaseModel):
    title: NonBlankStr | None = None
    message: NonBlankStr | None = None
    pinned: bool | None = None
    text: NonBlankStr | None = None


class AnnouncementResponse(BaseModel):
    id: str
    title: str
    message: str
    pinned: bool
    text: str
    society_id: str
    created_by: str
    created_at: datetime
    updated_at: datetime


class AnnouncementPageResponse(BaseModel):
    items: list[AnnouncementResponse]
    next_cursor: str | None = None


# --- Complaints ---
ComplaintState = Literal["pending", "in_progress", "resolved"]


class ComplaintActivity(BaseModel):
    status: ComplaintState
    at: datetime
    note: str | None = None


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
    status: ComplaintState
    society_id: str
    created_at: datetime
    updated_at: datetime


class ExtendedComplaintResponse(BaseModel):
    id: str
    text: str
    created_by: str
    society_id: str
    status: ComplaintState
    history: list[ComplaintActivity]
    photos: list[str]
    created_at: datetime
    updated_at: datetime


class ComplaintMinePageResponse(BaseModel):
    items: list[ExtendedComplaintResponse]
    next_cursor: str | None = None
    open_count: int


class ComplaintPhotoPresignRequest(BaseModel):
    content_type: Literal["image/jpeg"]


class ComplaintPhotoPresignResponse(BaseModel):
    upload_url: str
    key: str


class ComplaintSubmissionCreate(BaseModel):
    text: NonBlankStr
    photos: list[str] = Field(default_factory=list, max_length=3)


class ComplaintTransitionRequest(BaseModel):
    status: Literal["in_progress", "resolved"]
    note: str | None = None


# --- Products & Catalogue ---
class ProductResponse(BaseModel):
    id: str
    name: str
    category: str
    image_url: str | None = None
    unit: str
    price_paise: int = Field(..., ge=0)
    available: bool
    max_quantity: int = Field(..., ge=1)


class ProductPageResponse(BaseModel):
    items: list[ProductResponse]
    next_cursor: str | None = None
    categories: list[str]


# --- Orders ---
OrderStatus = Literal["placed", "confirmed", "out_for_delivery", "delivered", "cancelled"]


class OrderItemInput(BaseModel):
    product_id: NonBlankStr
    quantity: StrictInt = Field(..., ge=1)


class OrderPlacementRequest(BaseModel):
    items: list[OrderItemInput] = Field(..., min_length=1)
    delivery_note: str | None = Field(default=None, max_length=300)
    payment_method: Literal["pay_on_delivery"]

    @model_validator(mode="after")
    def validate_unique_products(self) -> "OrderPlacementRequest":
        product_ids = [item.product_id for item in self.items]
        if len(product_ids) != len(set(product_ids)):
            raise ValueError("Duplicate product_id in items")
        return self


class OrderQuoteRequest(BaseModel):
    items: list[OrderItemInput] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_unique_products(self) -> "OrderQuoteRequest":
        product_ids = [item.product_id for item in self.items]
        if len(product_ids) != len(set(product_ids)):
            raise ValueError("Duplicate product_id in items")
        return self


class OrderLineResponse(BaseModel):
    product_id: str
    quantity: int
    name: str
    unit: str
    price_paise: int
    line_total_paise: int


class OrderQuoteResponse(BaseModel):
    items: list[OrderLineResponse]
    total_paise: int


class OrderHistoryEvent(BaseModel):
    status: OrderStatus
    at: datetime


class OrderResponse(BaseModel):
    id: str
    resident_id: str
    society_id: str
    wing_no: str
    flat_no: str
    delivery_note: str | None = None
    payment_method: Literal["pay_on_delivery"]
    items: list[OrderLineResponse]
    total_paise: int
    status: OrderStatus
    created_at: datetime
    history: list[OrderHistoryEvent]


class OrderPageResponse(BaseModel):
    items: list[OrderResponse]
    next_cursor: str | None = None
