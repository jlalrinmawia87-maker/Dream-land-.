"""Pydantic v2 models for validation and serialization"""

from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Optional, List, Literal
from datetime import datetime, date, time
from bson import ObjectId
import re


# ── Helpers ──────────────────────────────────────────────────────
class PyObjectId(str):
    @classmethod
    def __get_validators__(cls):
        yield cls.validate

    @classmethod
    def validate(cls, v):
        if not ObjectId.is_valid(v):
            raise ValueError("Invalid ObjectId")
        return str(v)


# ── Menu Models ──────────────────────────────────────────────────
class MenuItemBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    category: Literal["starter", "main", "chinese", "fastfood", "dessert", "beverage"]
    price: float = Field(..., gt=0, le=10000)
    description: str = Field(..., min_length=10, max_length=400)
    image_url: str = Field(..., min_length=5)
    is_vegetarian: bool = False
    is_available: bool = True
    spice_level: Literal["mild", "medium", "hot", "very_hot"] = "medium"
    allergens: List[str] = []
    calories: Optional[int] = None
    prep_time_mins: Optional[int] = None
    tags: List[str] = []


class MenuItemCreate(MenuItemBase):
    pass


class MenuItemUpdate(BaseModel):
    name: Optional[str] = None
    price: Optional[float] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    is_available: Optional[bool] = None
    spice_level: Optional[str] = None
    tags: Optional[List[str]] = None
    calories: Optional[int] = None


class MenuItem(MenuItemBase):
    id: str
    created_at: datetime
    updated_at: datetime

    class Config:
        populate_by_name = True


# ── Reservation Models ───────────────────────────────────────────
class GuestInfo(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(..., min_length=10, max_length=15)
    special_requests: Optional[str] = Field(None, max_length=500)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v):
        digits = re.sub(r"[^0-9]", "", v)
        if len(digits) < 10:
            raise ValueError("Phone must have at least 10 digits")
        return v


class ReservationCreate(BaseModel):
    service_type: Literal["restaurant", "hotel", "banquet", "private_dining"]
    guest: GuestInfo
    num_guests: int = Field(..., ge=1, le=500)
    check_in_date: date
    check_in_time: Optional[str] = None          # "19:30"
    check_out_date: Optional[date] = None        # for hotel
    room_type: Optional[Literal["standard", "deluxe", "suite", "presidential"]] = None
    table_preference: Optional[Literal["indoor", "outdoor", "private"]] = None
    occasion: Optional[str] = None
    advance_payment: bool = False

    @field_validator("check_in_date")
    @classmethod
    def date_not_past(cls, v):
        if v < date.today():
            raise ValueError("Booking date cannot be in the past")
        return v


class ReservationUpdate(BaseModel):
    status: Optional[Literal["pending", "confirmed", "cancelled", "completed", "no_show"]] = None
    special_requests: Optional[str] = None
    table_number: Optional[int] = None
    room_number: Optional[str] = None
    admin_notes: Optional[str] = None


class Reservation(ReservationCreate):
    id: str
    booking_ref: str
    status: str = "pending"
    payment_status: str = "unpaid"
    payment_id: Optional[str] = None
    amount_paid: float = 0.0
    table_number: Optional[int] = None
    room_number: Optional[str] = None
    admin_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# ── Auth Models ──────────────────────────────────────────────────
class AdminLogin(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)


class AdminCreate(BaseModel):
    name: str
    email: EmailStr
    password: str = Field(..., min_length=8)
    role: Literal["admin", "manager", "viewer"] = "manager"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    name: str


# ── AI Chat Models ────────────────────────────────────────────────
class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    history: List[ChatMessage] = []
    preferences: Optional[dict] = None    # {"veg": True, "spicy": False, "budget": 300}


class ChatResponse(BaseModel):
    reply: str
    suggestions: List[str] = []          # suggested menu item names
    intent: Optional[str] = None


# ── Payment Models ────────────────────────────────────────────────
class PaymentCreate(BaseModel):
    booking_ref: str
    amount: float = Field(..., gt=0)


class PaymentVerify(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    booking_ref: str


# ── Response Wrappers ─────────────────────────────────────────────
class SuccessResponse(BaseModel):
    success: bool = True
    message: str
    data: Optional[dict] = None


class PaginatedResponse(BaseModel):
    success: bool = True
    total: int
    page: int
    limit: int
    data: list
