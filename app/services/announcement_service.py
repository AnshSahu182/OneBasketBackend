from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import DESCENDING

from app.core.pagination import build_next_cursor, parse_cursor
from app.models.schemas import (
    AnnouncementCreate,
    AnnouncementPageResponse,
    AnnouncementResponse,
    AnnouncementUpdate,
)


def _parse_object_id(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid announcement ID",
        )


def _to_response(doc: dict) -> AnnouncementResponse:
    text = doc.get("text", "")
    title = doc.get("title")
    message = doc.get("message")
    if title is None:
        title = ""
    if message is None:
        message = text
    return AnnouncementResponse(
        id=str(doc["_id"]),
        title=title,
        message=message,
        pinned=bool(doc.get("pinned", False)),
        text=text or (f"{title}\n\n{message}".strip() if title else message),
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

    title = body.title or ""
    message = body.message or body.text or ""
    text = body.text or (f"{title}\n\n{message}".strip() if title else message)

    now = datetime.now(timezone.utc)
    doc = {
        "title": title,
        "message": message,
        "pinned": body.pinned,
        "text": text,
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
    cursor: str | None,
    limit: int,
    db: AsyncIOMotorDatabase,
) -> AnnouncementPageResponse:
    offset = parse_cursor(cursor)
    db_cursor = (
        db["announcements"]
        .find({"society_id": society_id})
        .sort([("pinned", DESCENDING), ("created_at", DESCENDING), ("_id", DESCENDING)])
        .skip(offset)
        .limit(limit + 1)
    )
    docs = [doc async for doc in db_cursor]
    next_cursor = build_next_cursor(offset, limit, len(docs))
    items = [_to_response(doc) for doc in docs[:limit]]
    return AnnouncementPageResponse(items=items, next_cursor=next_cursor)


async def get_announcement(
    announcement_id: str,
    society_id: str | None,
    db: AsyncIOMotorDatabase,
) -> AnnouncementResponse:
    oid = _parse_object_id(announcement_id)
    doc = await db["announcements"].find_one({"_id": oid, "society_id": society_id})
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Announcement not found",
        )
    return _to_response(doc)


async def update_announcement(
    announcement_id: str,
    body: AnnouncementUpdate,
    society_id: str | None,
    db: AsyncIOMotorDatabase,
) -> AnnouncementResponse:
    oid = _parse_object_id(announcement_id)
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )

    existing = await db["announcements"].find_one({"_id": oid, "society_id": society_id})
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Announcement not found",
        )

    title = updates.get("title", existing.get("title", ""))
    message = updates.get("message", existing.get("message", existing.get("text", "")))
    if "text" in updates and "message" not in updates:
        message = updates["text"]
        updates["message"] = message
    if "text" not in updates:
        updates["text"] = f"{title}\n\n{message}".strip() if title else message

    updates["updated_at"] = datetime.now(timezone.utc)
    updated = await db["announcements"].find_one_and_update(
        {"_id": oid, "society_id": society_id},
        {"$set": updates},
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
