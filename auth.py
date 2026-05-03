"""Auth Routes — admin login, registration, token management"""

from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime
import logging

from core.database import get_db
from core.security import hash_password, verify_password, create_access_token, get_current_admin
from models.schemas import AdminLogin, AdminCreate, TokenResponse

router = APIRouter()
logger = logging.getLogger("dreamland.auth")


@router.post("/login", response_model=TokenResponse, summary="Admin login")
async def login(body: AdminLogin, db=Depends(get_db)):
    user = await db.users.find_one({"email": body.email.lower()})
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    if not user.get("is_active", True):
        raise HTTPException(403, "Account disabled. Contact super-admin.")

    token = create_access_token({"sub": str(user["_id"]), "email": user["email"], "role": user["role"]})
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login": datetime.utcnow()}})
    logger.info(f"Admin login: {body.email}")
    return TokenResponse(access_token=token, role=user["role"], name=user["name"])


@router.post("/register", summary="Create admin user (super-admin only)")
async def register(body: AdminCreate, db=Depends(get_db), admin=Depends(get_current_admin)):
    if admin.get("role") not in ("admin",):
        raise HTTPException(403, "Only super-admin can create users")
    existing = await db.users.find_one({"email": body.email.lower()})
    if existing:
        raise HTTPException(409, "Email already registered")

    doc = {
        "name": body.name,
        "email": body.email.lower(),
        "password_hash": hash_password(body.password),
        "role": body.role,
        "is_active": True,
        "created_at": datetime.utcnow(),
        "last_login": None,
    }
    await db.users.insert_one(doc)
    logger.info(f"New admin created: {body.email} role={body.role}")
    return {"success": True, "message": f"Admin '{body.name}' created with role '{body.role}'"}


@router.post("/seed-admin", summary="Create first super-admin (run once)")
async def seed_admin(db=Depends(get_db)):
    count = await db.users.count_documents({})
    if count > 0:
        raise HTTPException(409, "Admin already exists. Use /login.")
    doc = {
        "name": "J Lalrinmawia",
        "email": "jlalrinmawia87@gmail.com",
        "password_hash": hash_password("DreamLand@2025"),
        "role": "admin",
        "is_active": True,
        "created_at": datetime.utcnow(),
        "last_login": None,
    }
    await db.users.insert_one(doc)
    return {
        "success": True,
        "message": "Super-admin created. Login with jlalrinmawia87@gmail.com / DreamLand@2025. CHANGE PASSWORD IMMEDIATELY.",
    }


@router.get("/me", summary="Get current admin profile")
async def me(db=Depends(get_db), admin=Depends(get_current_admin)):
    from bson import ObjectId
    user = await db.users.find_one({"_id": ObjectId(admin["sub"])}, {"password_hash": 0})
    if not user:
        raise HTTPException(404, "User not found")
    user["id"] = str(user.pop("_id"))
    return {"success": True, "data": user}
