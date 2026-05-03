"""Admin Routes — analytics, dashboard aggregations"""

from fastapi import APIRouter, Depends
from datetime import datetime, timedelta
from core.database import get_db
from core.security import get_current_admin

router = APIRouter()


@router.get("/dashboard", summary="Full dashboard data (admin)")
async def dashboard(db=Depends(get_db), admin=Depends(get_current_admin)):
    today = str(datetime.utcnow().date())
    week_ago = str((datetime.utcnow() - timedelta(days=7)).date())

    total_res = await db.reservations.count_documents({})
    today_res = await db.reservations.count_documents({"check_in_date": today})
    confirmed = await db.reservations.count_documents({"status": "confirmed"})
    pending = await db.reservations.count_documents({"status": "pending"})
    cancelled = await db.reservations.count_documents({"status": "cancelled"})
    total_menu = await db.menu_items.count_documents({})
    avail_menu = await db.menu_items.count_documents({"is_available": True})

    # Revenue
    revenue_pipeline = [
        {"$match": {"payment_status": "paid"}},
        {"$group": {"_id": None, "total": {"$sum": "$amount_paid"}}},
    ]
    rev_result = await db.reservations.aggregate(revenue_pipeline).to_list(1)
    total_revenue = rev_result[0]["total"] if rev_result else 0

    # Recent 5 bookings
    recent = await db.reservations.find().sort("created_at", -1).limit(5).to_list(5)
    for r in recent:
        r["id"] = str(r.pop("_id"))

    # Weekly trend
    weekly_pipeline = [
        {"$match": {"check_in_date": {"$gte": week_ago}}},
        {"$group": {"_id": "$check_in_date", "count": {"$sum": 1}}},
        {"$sort": {"_id": 1}},
    ]
    weekly_trend = await db.reservations.aggregate(weekly_pipeline).to_list(7)

    # Service type breakdown
    service_pipeline = [
        {"$group": {"_id": "$service_type", "count": {"$sum": 1}}},
    ]
    service_breakdown = await db.reservations.aggregate(service_pipeline).to_list(10)

    # Chat stats
    total_chats = await db.chat_logs.count_documents({})
    intent_pipeline = [
        {"$group": {"_id": "$intent", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    intent_stats = await db.chat_logs.aggregate(intent_pipeline).to_list(10)

    return {
        "success": True,
        "data": {
            "reservations": {
                "total": total_res,
                "today": today_res,
                "confirmed": confirmed,
                "pending": pending,
                "cancelled": cancelled,
            },
            "menu": {"total": total_menu, "available": avail_menu},
            "revenue": {"total": total_revenue},
            "recent_bookings": recent,
            "weekly_trend": weekly_trend,
            "service_breakdown": {s["_id"]: s["count"] for s in service_breakdown},
            "ai_chat": {
                "total_conversations": total_chats,
                "intent_breakdown": {i["_id"]: i["count"] for i in intent_stats},
            },
        },
    }
