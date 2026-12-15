from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import DESCENDING

from app.models.schemas import AnnouncementCreate, AnnouncementResponse, AnnouncementUpdate


def _parse_object_id(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid announcement ID",
        )


def _to_response(doc: dict) -> AnnouncementResponse:
    return AnnouncementResponse(
        id=str(doc["_id"]),
        text=doc["text"],
        society_id=doc["society_id"],
        created_by=doc["created_by"],
        created_at=doc["created_at"],
        updated_at=doc.get("updated_at", doc["created_at"]),
    )


async def create_announcement(
    body: AnnouncementCreate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> AnnouncementResponse:
    society_id = current_user.get("society_id")
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not assigned to a society",
        )

    now = datetime.now(timezone.utc)
    doc = {
        "text": body.text,
        "society_id": society_id,
        "created_by": current_user["_id"],
        "created_at": now,
        "updated_at": now,
    }
    result = await db["announcements"].insert_one(doc)
    doc["_id"] = result.inserted_id
    return _to_response(doc)


async def list_announcements(
    society_id: str | None,
    db: AsyncIOMotorDatabase,
) -> list[AnnouncementResponse]:
    cursor = db["announcements"].find({"society_id": society_id}).sort("created_at", DESCENDING)
    return [_to_response(doc) async for doc in cursor]


async def update_announcement(
    announcement_id: str,
    body: AnnouncementUpdate,
    society_id: str | None,
    db: AsyncIOMotorDatabase,
) -> AnnouncementResponse:
    oid = _parse_object_id(announcement_id)
    updated = await db["announcements"].find_one_and_update(
        {"_id": oid, "society_id": society_id},
        {"$set": {"text": body.text, "updated_at": datetime.now(timezone.utc)}},
        return_document=True,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Announcement not found",
        )
    return _to_response(updated)


async def delete_announcement(
    announcement_id: str,
    society_id: str | None,
    db: AsyncIOMotorDatabase,
) -> None:
    oid = _parse_object_id(announcement_id)
    result = await db["announcements"].delete_one({"_id": oid, "society_id": society_id})
    if result.deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Announcement not found",
        )
