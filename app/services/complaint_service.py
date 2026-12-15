from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import DESCENDING

from app.models.schemas import (
    ComplaintCreate,
    ComplaintResponse,
    ComplaintStatusUpdate,
    ComplaintUpdate,
)


def _parse_object_id(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid complaint ID",
        )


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


async def create_complaint(
    body: ComplaintCreate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ComplaintResponse:
    society_id = current_user.get("society_id")
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not assigned to a society",
        )

    now = datetime.now(timezone.utc)
    doc = {
        "text": body.text,
        "created_by": current_user["_id"],
        "status": "pending",
        "society_id": society_id,
        "created_at": now,
        "updated_at": now,
    }
    result = await db["complaints"].insert_one(doc)
    doc["_id"] = result.inserted_id
    return _to_response(doc)


async def list_complaints(
    society_id: str | None,
    db: AsyncIOMotorDatabase,
) -> list[ComplaintResponse]:
    cursor = db["complaints"].find({"society_id": society_id}).sort("created_at", DESCENDING)
    return [_to_response(doc) async for doc in cursor]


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
    updated = await db["complaints"].find_one_and_update(
        {"_id": oid, "society_id": society_id},
        {"$set": {"status": body.status, "updated_at": datetime.now(timezone.utc)}},
        return_document=True,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    return _to_response(updated)
