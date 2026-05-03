"""Async MongoDB connection using Motor driver"""

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from typing import Optional
import logging

from core.config import settings

logger = logging.getLogger("dreamland.db")

_client: Optional[AsyncIOMotorClient] = None
_db: Optional[AsyncIOMotorDatabase] = None


async def connect_db():
    global _client, _db
    logger.info(f"Connecting to MongoDB at {settings.MONGODB_URL[:30]}…")
    _client = AsyncIOMotorClient(settings.MONGODB_URL)
    _db = _client[settings.DB_NAME]
    # Ping to verify connection
    await _client.admin.command("ping")
    logger.info("✅ MongoDB connected successfully")
    await _create_indexes()


async def close_db():
    global _client
    if _client:
        _client.close()
        logger.info("MongoDB connection closed")


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("Database not initialized. Call connect_db() first.")
    return _db


async def _create_indexes():
    """Create performance indexes on startup"""
    db = get_db()
    # Reservations
    await db.reservations.create_index("booking_ref", unique=True)
    await db.reservations.create_index("check_in_date")
    await db.reservations.create_index("status")
    await db.reservations.create_index("guest_email")
    # Menu
    await db.menu_items.create_index("category")
    await db.menu_items.create_index("is_available")
    await db.menu_items.create_index([("name", "text"), ("description", "text")])
    # Users (admin)
    await db.users.create_index("email", unique=True)
    logger.info("✅ Database indexes created")
