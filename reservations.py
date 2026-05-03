"""Reservation Routes — booking logic, availability, notifications"""

from fastapi import APIRouter, HTTPException, Depends, Query, BackgroundTasks
from bson import ObjectId
from datetime import datetime
import random, string, logging

from core.database import get_db
from core.security import get_current_admin
from models.schemas import ReservationCreate, ReservationUpdate
from services.notifications import send_booking_email, send_whatsapp_confirmation

router = APIRouter()
logger = logging.getLogger("dreamland.reservations")


def _gen_ref() -> str:
    """Generate unique booking reference e.g. JLDL-A3K9P"""
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
    return f"JLDL-{suffix}"


def _serialize(doc: dict) -> dict:
    doc["id"] = str(doc.pop("_id"))
    if "check_in_date" in doc:
        doc["check_in_date"] = str(doc["check_in_date"])
    if "check_out_date" in doc and doc["check_out_date"]:
        doc["check_out_date"] = str(doc["check_out_date"])
    return doc


# ── PUBLIC: Create reservation ────────────────────────────────────
@router.post("/", summary="Create a new reservation")
async def create_reservation(
    body: ReservationCreate,
    background_tasks: BackgroundTasks,
    db=Depends(get_db),
):
    # Availability check
    conflict_query = {
        "check_in_date": str(body.check_in_date),
        "service_type": body.service_type,
        "status": {"$in": ["pending", "confirmed"]},
    }
    existing_count = await db.reservations.count_documents(conflict_query)

    MAX_SLOTS = {"restaurant": 30, "hotel": 20, "banquet": 5, "private_dining": 3}
    max_allowed = MAX_SLOTS.get(body.service_type, 10)

    if existing_count >= max_allowed:
        raise HTTPException(
            409,
            f"No availability for {body.service_type} on {body.check_in_date}. "
            "Please choose another date.",
        )

    # Build document
    ref = _gen_ref()
    while await db.reservations.find_one({"booking_ref": ref}):
        ref = _gen_ref()

    now = datetime.utcnow()
    doc = body.model_dump()
    doc["check_in_date"] = str(body.check_in_date)
    if body.check_out_date:
        doc["check_out_date"] = str(body.check_out_date)
    doc.update({
        "booking_ref": ref,
        "status": "pending",
        "payment_status": "unpaid",
        "payment_id": None,
        "amount_paid": 0.0,
        "table_number": None,
        "room_number": None,
        "admin_notes": None,
        "created_at": now,
        "updated_at": now,
    })

    result = await db.reservations.insert_one(doc)
    created = await db.reservations.find_one({"_id": result.inserted_id})
    serialized = _serialize(created)

    # Send notifications in background
    background_tasks.add_task(send_booking_email, serialized)
    background_tasks.add_task(send_whatsapp_confirmation, serialized)

    logger.info(f"New reservation {ref} for {body.guest.name}")
    return {
        "success": True,
        "message": "Reservation received! Confirmation sent to your email & WhatsApp.",
        "data": {"booking_ref": ref, "status": "pending"},
    }


# ── PUBLIC: Check booking status ──────────────────────────────────
@router.get("/status/{booking_ref}", summary="Check booking status")
async def get_booking_status(booking_ref: str, db=Depends(get_db)):
    booking = await db.reservations.find_one({"booking_ref": booking_ref.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found. Check your reference number.")
    s = _serialize(booking)
    # Return limited public fields
    return {
        "success": True,
        "data": {
            "booking_ref": s["booking_ref"],
            "status": s["status"],
            "service_type": s["service_type"],
            "check_in_date": s["check_in_date"],
            "num_guests": s["num_guests"],
            "payment_status": s["payment_status"],
        },
    }


# ── ADMIN: Get all reservations ───────────────────────────────────
@router.get("/admin/all", summary="Get all reservations (admin)")
async def admin_get_reservations(
    status: str = Query(None),
    service_type: str = Query(None),
    date: str = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db=Depends(get_db),
    admin=Depends(get_current_admin),
):
    query: dict = {}
    if status:
        query["status"] = status
    if service_type:
        query["service_type"] = service_type
    if date:
        query["check_in_date"] = date

    total = await db.reservations.count_documents(query)
    skip = (page - 1) * limit
    items = (
        await db.reservations.find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(limit)
        .to_list(limit)
    )
    return {
        "success": True,
        "total": total,
        "page": page,
        "limit": limit,
        "data": [_serialize(i) for i in items],
    }


# ── ADMIN: Update reservation ─────────────────────────────────────
@router.put("/admin/{booking_ref}", summary="Update reservation (admin)")
async def admin_update_reservation(
    booking_ref: str,
    body: ReservationUpdate,
    db=Depends(get_db),
    admin=Depends(get_current_admin),
):
    update_data = {k: v for k, v in body.model_dump().items() if v is not None}
    update_data["updated_at"] = datetime.utcnow()

    result = await db.reservations.update_one(
        {"booking_ref": booking_ref.upper()}, {"$set": update_data}
    )
    if result.matched_count == 0:
        raise HTTPException(404, "Booking not found")

    updated = await db.reservations.find_one({"booking_ref": booking_ref.upper()})
    logger.info(f"Reservation {booking_ref} updated to status={body.status} by admin")
    return {"success": True, "message": "Reservation updated", "data": _serialize(updated)}


# ── ADMIN: Dashboard stats ────────────────────────────────────────
@router.get("/admin/stats", summary="Dashboard statistics (admin)")
async def admin_stats(db=Depends(get_db), admin=Depends(get_current_admin)):
    pipeline = [
        {"$group": {"_id": "$status", "count": {"$sum": 1}, "revenue": {"$sum": "$amount_paid"}}},
    ]
    status_stats = await db.reservations.aggregate(pipeline).to_list(20)
    total = await db.reservations.count_documents({})
    menu_count = await db.menu_items.count_documents({})
    today = str(datetime.utcnow().date())
    today_bookings = await db.reservations.count_documents({"check_in_date": today})

    return {
        "success": True,
        "data": {
            "total_reservations": total,
            "today_bookings": today_bookings,
            "menu_items": menu_count,
            "by_status": {s["_id"]: {"count": s["count"], "revenue": s["revenue"]} for s in status_stats},
        },
    }
