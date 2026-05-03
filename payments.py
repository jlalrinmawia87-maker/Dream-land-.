"""Payment Routes — Razorpay integration for advance booking payments"""

from fastapi import APIRouter, HTTPException, Depends, Request
from datetime import datetime
import hmac, hashlib, logging

from core.config import settings
from core.database import get_db
from models.schemas import PaymentCreate, PaymentVerify

router = APIRouter()
logger = logging.getLogger("dreamland.payments")

# Razorpay client (lazy init)
_razorpay = None

def get_razorpay():
    global _razorpay
    if _razorpay is None:
        try:
            import razorpay
            _razorpay = razorpay.Client(
                auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
            )
        except ImportError:
            raise HTTPException(500, "Razorpay SDK not installed. Run: pip install razorpay")
    return _razorpay


# ── Create Razorpay Order ─────────────────────────────────────────
@router.post("/create-order", summary="Create Razorpay payment order")
async def create_order(body: PaymentCreate, db=Depends(get_db)):
    booking = await db.reservations.find_one({"booking_ref": body.booking_ref.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking.get("payment_status") == "paid":
        raise HTTPException(409, "Booking already paid")

    try:
        client = get_razorpay()
        # Amount in paise (₹1 = 100 paise)
        amount_paise = int(body.amount * 100)
        order = client.order.create({
            "amount": amount_paise,
            "currency": "INR",
            "receipt": body.booking_ref,
            "notes": {
                "booking_ref": body.booking_ref,
                "guest_name": booking["guest"]["name"],
                "service": booking["service_type"],
            },
        })

        # Store order ID in booking
        await db.reservations.update_one(
            {"booking_ref": body.booking_ref.upper()},
            {"$set": {"razorpay_order_id": order["id"], "updated_at": datetime.utcnow()}},
        )

        return {
            "success": True,
            "data": {
                "order_id": order["id"],
                "amount": amount_paise,
                "currency": "INR",
                "key": settings.RAZORPAY_KEY_ID,
                "booking_ref": body.booking_ref,
                "guest_name": booking["guest"]["name"],
                "guest_email": booking["guest"]["email"],
                "guest_phone": booking["guest"]["phone"],
            },
        }
    except Exception as e:
        logger.error(f"Razorpay order creation failed: {e}")
        raise HTTPException(500, f"Payment gateway error: {str(e)}")


# ── Verify Payment ────────────────────────────────────────────────
@router.post("/verify", summary="Verify Razorpay payment signature")
async def verify_payment(body: PaymentVerify, db=Depends(get_db)):
    # Cryptographic signature verification
    expected = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode(),
        f"{body.razorpay_order_id}|{body.razorpay_payment_id}".encode(),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected, body.razorpay_signature):
        raise HTTPException(400, "Payment signature verification failed. Do not proceed.")

    # Mark booking as paid
    result = await db.reservations.update_one(
        {"booking_ref": body.booking_ref.upper()},
        {
            "$set": {
                "payment_status": "paid",
                "payment_id": body.razorpay_payment_id,
                "status": "confirmed",
                "updated_at": datetime.utcnow(),
            }
        },
    )
    if result.matched_count == 0:
        raise HTTPException(404, "Booking not found during payment verification")

    logger.info(f"Payment verified for {body.booking_ref}: {body.razorpay_payment_id}")
    return {
        "success": True,
        "message": "Payment confirmed! Your booking is now guaranteed.",
        "data": {
            "payment_id": body.razorpay_payment_id,
            "booking_ref": body.booking_ref,
            "status": "confirmed",
        },
    }


# ── Webhook ───────────────────────────────────────────────────────
@router.post("/webhook", summary="Razorpay webhook handler")
async def razorpay_webhook(request: Request, db=Depends(get_db)):
    body = await request.body()
    signature = request.headers.get("X-Razorpay-Signature", "")
    expected = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode(), body, hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected, signature):
        raise HTTPException(400, "Invalid webhook signature")

    import json
    event = json.loads(body)
    event_type = event.get("event")

    if event_type == "payment.captured":
        payment = event["payload"]["payment"]["entity"]
        booking_ref = payment.get("receipt", "")
        if booking_ref:
            await db.reservations.update_one(
                {"booking_ref": booking_ref},
                {"$set": {"payment_status": "paid", "status": "confirmed", "updated_at": datetime.utcnow()}},
            )
            logger.info(f"Webhook: payment captured for {booking_ref}")

    elif event_type == "payment.failed":
        payment = event["payload"]["payment"]["entity"]
        booking_ref = payment.get("receipt", "")
        if booking_ref:
            await db.reservations.update_one(
                {"booking_ref": booking_ref},
                {"$set": {"payment_status": "failed", "updated_at": datetime.utcnow()}},
            )

    return {"status": "ok"}
