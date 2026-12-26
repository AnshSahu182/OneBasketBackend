from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING

from app.core.config import settings


class Database:
    client: AsyncIOMotorClient | None = None
    db: AsyncIOMotorDatabase | None = None


db_state = Database()


def get_db() -> AsyncIOMotorDatabase:
    if db_state.db is None:
        raise RuntimeError("Database is not initialized.")
    return db_state.db


async def connect_db() -> None:
    db_state.client = AsyncIOMotorClient(settings.MONGODB_URL)
    db_state.db = db_state.client[settings.MONGODB_DATABASE]
    await init_indexes(db_state.db)
    await seed_default_admin(db_state.db)


async def close_db() -> None:
    if db_state.client is not None:
        db_state.client.close()
        db_state.client = None
        db_state.db = None


async def init_indexes(db: AsyncIOMotorDatabase) -> None:
    await db["users"].create_index([("phone_number", ASCENDING)], unique=True)
    await db["users"].create_index([("society_id", ASCENDING)])
    await db["announcements"].create_index([("society_id", ASCENDING)])
    await db["complaints"].create_index([("society_id", ASCENDING)])
    await db["complaint_photos"].create_index([("key", ASCENDING)], unique=True)
    await db["complaint_photos"].create_index([("society_id", ASCENDING)])
    await db["otp_sessions"].create_index([("phone_number", ASCENDING)], unique=True)
    await db["products"].create_index([("category", ASCENDING), ("name", ASCENDING)])
    await db["orders"].create_index([("society_id", ASCENDING), ("resident_id", ASCENDING)])
    await db["order_idempotency"].create_index(
        [("society_id", ASCENDING), ("resident_id", ASCENDING), ("key", ASCENDING)],
        unique=True,
    )


async def seed_default_admin(db: AsyncIOMotorDatabase) -> None:
    existing_admin = await db["users"].find_one({"role": "admin"})
    if existing_admin is None:
        now = datetime.now(timezone.utc)
        await db["users"].insert_one(
            {
                "name": settings.DEFAULT_ADMIN_NAME,
                "phone_number": settings.DEFAULT_ADMIN_PHONE,
                "is_phone_number_verified": False,
                "role": "admin",
                "flat_no": "",
                "wing_no": "",
                "society_id": None,
                "created_at": now,
                "updated_at": now,
            }
        )
