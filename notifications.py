"""Notification Services — Email (Resend) + WhatsApp (Twilio)"""

import httpx, logging
from core.config import settings

logger = logging.getLogger("dreamland.notifications")


# ── Email via Resend ──────────────────────────────────────────────
async def send_booking_email(booking: dict):
    if not settings.RESEND_API_KEY:
        logger.warning("RESEND_API_KEY not set — skipping email")
        return

    guest = booking.get("guest", {})
    ref = booking.get("booking_ref", "N/A")
    service = booking.get("service_type", "").replace("_", " ").title()
    date = booking.get("check_in_date", "TBD")
    guests = booking.get("num_guests", 1)

    html = f"""
<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#06040A;font-family:'Georgia',serif">
  <div style="max-width:560px;margin:0 auto;padding:48px 24px">
    <div style="text-align:center;margin-bottom:40px">
      <h1 style="font-size:28px;color:#C9A84C;font-weight:300;letter-spacing:4px;margin:0">
        J LALRINMAWIA DREAM LAND
      </h1>
      <p style="font-size:11px;color:#7A7065;letter-spacing:3px;margin:8px 0 0">
        LUXURY HOTEL &amp; RESTAURANT
      </p>
    </div>
    <div style="border:1px solid rgba(201,168,76,0.25);padding:40px">
      <h2 style="color:#F0EBE0;font-size:22px;font-weight:300;margin:0 0 8px">
        Reservation Received ✦
      </h2>
      <p style="color:#A09888;font-size:14px;line-height:1.8;margin:0 0 32px">
        Dear {guest.get('name', 'Valued Guest')}, your reservation is confirmed and our team is preparing for your arrival.
      </p>
      <div style="background:rgba(201,168,76,0.06);border-left:2px solid #C9A84C;padding:20px 24px;margin-bottom:32px">
        <table style="width:100%;border-collapse:collapse">
          <tr><td style="padding:6px 0;color:#7A7065;font-size:12px;letter-spacing:1px">BOOKING REF</td>
              <td style="padding:6px 0;color:#C9A84C;font-size:16px;font-weight:bold;text-align:right">{ref}</td></tr>
          <tr><td style="padding:6px 0;color:#7A7065;font-size:12px">SERVICE</td>
              <td style="padding:6px 0;color:#F0EBE0;text-align:right">{service}</td></tr>
          <tr><td style="padding:6px 0;color:#7A7065;font-size:12px">DATE</td>
              <td style="padding:6px 0;color:#F0EBE0;text-align:right">{date}</td></tr>
          <tr><td style="padding:6px 0;color:#7A7065;font-size:12px">GUESTS</td>
              <td style="padding:6px 0;color:#F0EBE0;text-align:right">{guests} {'person' if guests == 1 else 'persons'}</td></tr>
          <tr><td style="padding:6px 0;color:#7A7065;font-size:12px">STATUS</td>
              <td style="padding:6px 0;color:#22c55e;text-align:right">Pending Confirmation</td></tr>
        </table>
      </div>
      <p style="color:#A09888;font-size:13px;line-height:1.8;margin:0 0 28px">
        We will confirm your booking within 2 hours. For immediate assistance, 
        WhatsApp or call us at <strong style="color:#C9A84C">+91 93877 32547</strong>
      </p>
      <a href="https://wa.me/919387732547" style="display:inline-block;background:#C9A84C;color:#06040A;padding:14px 36px;font-size:12px;letter-spacing:2px;text-decoration:none;font-weight:700">
        WHATSAPP US
      </a>
    </div>
    <p style="text-align:center;color:#3A3030;font-size:11px;margin-top:32px;letter-spacing:1px">
      © 2025 J Lalrinmawia Dream Land · jlalrinmawia87@gmail.com
    </p>
  </div>
</body>
</html>
"""

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}", "Content-Type": "application/json"},
                json={
                    "from": f"J Lalrinmawia Dream Land <{settings.FROM_EMAIL}>",
                    "to": [guest.get("email", settings.ADMIN_EMAIL)],
                    "bcc": [settings.ADMIN_EMAIL],
                    "subject": f"✦ Reservation Confirmed — {ref} | Dream Land",
                    "html": html,
                },
            )
            resp.raise_for_status()
            logger.info(f"Confirmation email sent for {ref} to {guest.get('email')}")
    except Exception as e:
        logger.error(f"Email send failed for {ref}: {e}")


# ── WhatsApp via Twilio ───────────────────────────────────────────
async def send_whatsapp_confirmation(booking: dict):
    if not settings.TWILIO_ACCOUNT_SID:
        logger.warning("Twilio not configured — skipping WhatsApp")
        return

    guest = booking.get("guest", {})
    ref = booking.get("booking_ref", "N/A")

    # Guest notification
    guest_phone = guest.get("phone", "").strip().replace(" ", "")
    if not guest_phone.startswith("+"):
        guest_phone = "+91" + guest_phone.lstrip("0")

    message = (
        f"✦ *J Lalrinmawia Dream Land*\n\n"
        f"Dear *{guest.get('name')}*, your reservation is received!\n\n"
        f"📋 Booking Ref: *{ref}*\n"
        f"🍽️ Service: {booking.get('service_type','').replace('_',' ').title()}\n"
        f"📅 Date: {booking.get('check_in_date')}\n"
        f"👥 Guests: {booking.get('num_guests')}\n\n"
        f"We'll confirm within 2 hours.\n"
        f"Questions? Reply to this message.\n\n"
        f"_Thank you for choosing Dream Land_ 🌟"
    )

    # Admin notification
    admin_message = (
        f"🔔 *New Booking Alert*\n\n"
        f"Ref: *{ref}*\n"
        f"Guest: {guest.get('name')} | {guest.get('phone')}\n"
        f"Email: {guest.get('email')}\n"
        f"Service: {booking.get('service_type')}\n"
        f"Date: {booking.get('check_in_date')}\n"
        f"Guests: {booking.get('num_guests')}\n"
        f"Special: {booking.get('guest',{}).get('special_requests','None')}"
    )

    try:
        from twilio.rest import Client as TwilioClient
        client = TwilioClient(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)

        # To guest
        client.messages.create(
            from_=settings.TWILIO_WHATSAPP_FROM,
            to=f"whatsapp:{guest_phone}",
            body=message,
        )
        # To admin
        client.messages.create(
            from_=settings.TWILIO_WHATSAPP_FROM,
            to=settings.HOTEL_WHATSAPP,
            body=admin_message,
        )
        logger.info(f"WhatsApp notifications sent for {ref}")
    except ImportError:
        logger.warning("Twilio not installed — run: pip install twilio")
    except Exception as e:
        logger.error(f"WhatsApp send failed for {ref}: {e}")
