import secrets
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from bson import Binary, ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import DESCENDING

from app.core.cloudinary import fetch_image_bytes, upload_image_bytes
from app.core.config import settings
from app.core.pagination import build_next_cursor, parse_cursor
from app.models.schemas import (
    ComplaintActivity,
    ComplaintCreate,
    ComplaintMinePageResponse,
    ComplaintPhotoPresignRequest,
    ComplaintPhotoPresignResponse,
    ComplaintResponse,
    ComplaintState,
    ComplaintStatusUpdate,
    ComplaintSubmissionCreate,
    ComplaintTransitionRequest,
    ComplaintUpdate,
    ExtendedComplaintResponse,
)

PHOTO_UPLOAD_TTL_MINUTES = 15
MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB

VALID_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"in_progress", "resolved"},
    "in_progress": {"resolved"},
    "resolved": set(),
}


def _parse_object_id(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid complaint ID",
        )


def _require_society_id(current_user: dict) -> str:
    society_id = current_user.get("society_id")
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not assigned to a society",
        )
    return society_id


def _build_history(doc: dict) -> list[ComplaintActivity]:
    raw_history = doc.get("history")
    if raw_history:
        return [
            ComplaintActivity(
                status=entry["status"],
                at=entry["at"],
                note=entry.get("note"),
            )
            for entry in raw_history
        ]
    created_at = doc["created_at"]
    history = [ComplaintActivity(status="pending", at=created_at, note=None)]
    if doc.get("status") in ("in_progress", "resolved"):
        history.append(
            ComplaintActivity(
                status=doc["status"],
                at=doc.get("updated_at", created_at),
                note=None,
            )
        )
    return history


def _to_response(doc: dict) -> ComplaintResponse:
    return ComplaintResponse(
        id=str(doc["_id"]),
        text=doc["text"],
        created_by=doc["created_by"],
        status=doc["status"],
        society_id=doc["society_id"],
        created_at=doc["created_at"],
        updated_at=doc.get("updated_at", doc["created_at"]),
    )


def _to_extended_response(doc: dict) -> ExtendedComplaintResponse:
    photo_keys = doc.get("photo_keys") or []
    photos = [f"/complaints/photos/{key}" for key in photo_keys]
    return ExtendedComplaintResponse(
        id=str(doc["_id"]),
        text=doc["text"],
        created_by=doc["created_by"],
        society_id=doc["society_id"],
        status=doc["status"],
        history=_build_history(doc),
        photos=photos,
        created_at=doc["created_at"],
        updated_at=doc.get("updated_at", doc["created_at"]),
    )


def _scope_filter(current_user: dict) -> dict:
    society_id = _require_society_id(current_user)
    query: dict = {"society_id": society_id}
    if current_user.get("role") == "resident":
        query["created_by"] = current_user["_id"]
    return query


async def create_complaint(
    body: ComplaintCreate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ComplaintResponse:
    society_id = _require_society_id(current_user)
    now = datetime.now(timezone.utc)
    doc = {
        "text": body.text,
        "created_by": current_user["_id"],
        "status": "pending",
        "society_id": society_id,
        "history": [{"status": "pending", "at": now, "note": None}],
        "photo_keys": [],
        "created_at": now,
        "updated_at": now,
    }
    result = await db["complaints"].insert_one(doc)
    doc["_id"] = result.inserted_id
    return _to_response(doc)


async def list_complaints(
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> list[ComplaintResponse]:
    query = _scope_filter(current_user)
    cursor = db["complaints"].find(query).sort("created_at", DESCENDING)
    return [_to_response(doc) async for doc in cursor]


async def list_my_complaints(
    status_filter: ComplaintState | None,
    cursor: str | None,
    limit: int,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ComplaintMinePageResponse:
    society_id = _require_society_id(current_user)
    offset = parse_cursor(cursor)

    base_query = {
        "society_id": society_id,
        "created_by": current_user["_id"],
    }
    open_count = await db["complaints"].count_documents(
        {**base_query, "status": {"$in": ["pending", "in_progress"]}}
    )

    query = dict(base_query)
    if status_filter is not None:
        query["status"] = status_filter

    db_cursor = (
        db["complaints"]
        .find(query)
        .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
        .skip(offset)
        .limit(limit + 1)
    )
    docs = [doc async for doc in db_cursor]
    next_cursor = build_next_cursor(offset, limit, len(docs))
    items = [_to_extended_response(doc) for doc in docs[:limit]]
    return ComplaintMinePageResponse(
        items=items,
        next_cursor=next_cursor,
        open_count=open_count,
    )


async def list_workflow_complaints(
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> list[ExtendedComplaintResponse]:
    query = _scope_filter(current_user)
    cursor = db["complaints"].find(query).sort([("created_at", DESCENDING), ("_id", DESCENDING)])
    return [_to_extended_response(doc) async for doc in cursor]


async def get_complaint_detail(
    complaint_id: str,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ExtendedComplaintResponse:
    oid = _parse_object_id(complaint_id)
    query = _scope_filter(current_user)
    query["_id"] = oid
    doc = await db["complaints"].find_one(query)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    return _to_extended_response(doc)


async def create_photo_upload(
    body: ComplaintPhotoPresignRequest,
    upload_url_builder: Callable[[str], str],
    current_user: dict[str, Any],
    db: AsyncIOMotorDatabase,
) -> ComplaintPhotoPresignResponse:
    society_id = _require_society_id(current_user)
    now = datetime.now(timezone.utc)
    key = f"{society_id}/{current_user['_id']}/{uuid4().hex}.jpg"
    upload_token = secrets.token_urlsafe(32)
    await db["complaint_photos"].insert_one(
        {
            "key": key,
            "upload_token": upload_token,
            "society_id": society_id,
            "created_by": current_user["_id"],
            "content_type": body.content_type,
            "uploaded": False,
            "data": None,
            "created_at": now,
            "expires_at": now + timedelta(minutes=PHOTO_UPLOAD_TTL_MINUTES),
        }
    )
    upload_url = upload_url_builder(upload_token)
    return ComplaintPhotoPresignResponse(upload_url=upload_url, key=key)


async def upload_photo_bytes(
    upload_token: str,
    content_type: str | None,
    payload: bytes,
    db: AsyncIOMotorDatabase,
) -> None:
    if not content_type or not content_type.lower().startswith("image/jpeg"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Content-Type must be image/jpeg",
        )
    if not payload or len(payload) > MAX_PHOTO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Photo payload must be between 1 byte and 5 MB",
        )

    photo_doc = await db["complaint_photos"].find_one({"upload_token": upload_token})
    if photo_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload URL not found")

    expires_at = photo_doc["expires_at"]
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > expires_at:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Upload URL expired")

    update_fields: dict[str, Any] = {
        "uploaded": True,
        "uploaded_at": datetime.now(timezone.utc),
    }
    if settings.CLOUDINARY_URL:
        uploaded = await upload_image_bytes(
            payload,
            folder=f"onebasket/complaints/{photo_doc['society_id']}",
            content_type=content_type,
        )
        update_fields["cloudinary_url"] = uploaded["secure_url"]
        update_fields["cloudinary_public_id"] = uploaded["public_id"]
        update_fields["data"] = None
    else:
        update_fields["data"] = Binary(payload)

    await db["complaint_photos"].update_one(
        {"_id": photo_doc["_id"]},
        {"$set": update_fields},
    )


async def get_photo_bytes(
    photo_key: str,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> bytes:
    query = _scope_filter(current_user)
    query["key"] = photo_key
    query["uploaded"] = True
    photo_doc = await db["complaint_photos"].find_one(query)
    if photo_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")
    if photo_doc.get("cloudinary_url"):
        return await fetch_image_bytes(photo_doc["cloudinary_url"])
    if photo_doc.get("data"):
        return bytes(photo_doc["data"])
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")


async def submit_complaint(
    body: ComplaintSubmissionCreate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ExtendedComplaintResponse:
    society_id = _require_society_id(current_user)
    if len(body.photos) != len(set(body.photos)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Duplicate photo keys are not allowed",
        )

    if body.photos:
        cursor = db["complaint_photos"].find(
            {
                "key": {"$in": body.photos},
                "society_id": society_id,
                "created_by": current_user["_id"],
                "uploaded": True,
            },
            {"key": 1},
        )
        found_keys = {doc["key"] async for doc in cursor}
        if len(found_keys) != len(body.photos):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="One or more photo keys are invalid or not uploaded",
            )

    now = datetime.now(timezone.utc)
    doc = {
        "text": body.text,
        "created_by": current_user["_id"],
        "status": "pending",
        "society_id": society_id,
        "history": [{"status": "pending", "at": now, "note": None}],
        "photo_keys": list(body.photos),
        "created_at": now,
        "updated_at": now,
    }
    result = await db["complaints"].insert_one(doc)
    doc["_id"] = result.inserted_id
    return _to_extended_response(doc)


async def transition_complaint(
    complaint_id: str,
    body: ComplaintTransitionRequest,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ExtendedComplaintResponse:
    oid = _parse_object_id(complaint_id)
    society_id = _require_society_id(current_user)
    existing = await db["complaints"].find_one({"_id": oid, "society_id": society_id})
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")

    current_status = existing["status"]
    allowed_next = VALID_TRANSITIONS.get(current_status, set())
    if body.status not in allowed_next:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot transition complaint from '{current_status}' to '{body.status}'",
        )

    now = datetime.now(timezone.utc)
    event = {"status": body.status, "at": now, "note": body.note}

    # Ensure legacy documents without a history array get their initial event preserved
    if "history" not in existing or not existing["history"]:
        initial_history = [
            {"status": "pending", "at": existing["created_at"], "note": None},
            event,
        ]
        updated = await db["complaints"].find_one_and_update(
            {"_id": oid, "society_id": society_id, "status": current_status},
            {"$set": {"status": body.status, "history": initial_history, "updated_at": now}},
            return_document=True,
        )
    else:
        updated = await db["complaints"].find_one_and_update(
            {"_id": oid, "society_id": society_id, "status": current_status},
            {
                "$set": {"status": body.status, "updated_at": now},
                "$push": {"history": event},
            },
            return_document=True,
        )

    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Complaint status changed concurrently",
        )
    return _to_extended_response(updated)


async def update_own_complaint(
    complaint_id: str,
    body: ComplaintUpdate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ComplaintResponse:
    oid = _parse_object_id(complaint_id)
    society_id = current_user.get("society_id")
    existing = await db["complaints"].find_one({"_id": oid, "society_id": society_id})
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    if existing["created_by"] != current_user["_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only update your own complaints",
        )
    if existing["status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only pending complaints can be updated",
        )

    updated = await db["complaints"].find_one_and_update(
        {"_id": oid, "society_id": society_id},
        {"$set": {"text": body.text, "updated_at": datetime.now(timezone.utc)}},
        return_document=True,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    return _to_response(updated)


async def delete_own_complaint(
    complaint_id: str,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> None:
    oid = _parse_object_id(complaint_id)
    society_id = current_user.get("society_id")
    existing = await db["complaints"].find_one({"_id": oid, "society_id": society_id})
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    if existing["created_by"] != current_user["_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own complaints",
        )

    await db["complaints"].delete_one({"_id": oid, "society_id": society_id})


async def update_complaint_status(
    complaint_id: str,
    body: ComplaintStatusUpdate,
    society_id: str | None,
    db: AsyncIOMotorDatabase,
) -> ComplaintResponse:
    oid = _parse_object_id(complaint_id)
    now = datetime.now(timezone.utc)
    updated = await db["complaints"].find_one_and_update(
        {"_id": oid, "society_id": society_id},
        {
            "$set": {"status": body.status, "updated_at": now},
            "$push": {"history": {"status": body.status, "at": now, "note": None}},
        },
        return_document=True,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    return _to_response(updated)
