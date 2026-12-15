from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.models.schemas import ResidentCreate, ResidentUpdate, UserResponse


def _parse_object_id(value: str, label: str = "user_id") -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label}",
        )


def _to_user_response(doc: dict) -> UserResponse:
    society_id = doc.get("society_id")
    now = datetime.now(timezone.utc)
    return UserResponse(
        id=str(doc["_id"]),
        name=doc["name"],
        phone_number=doc["phone_number"],
        is_phone_number_verified=doc.get("is_phone_number_verified", False),
        role=doc["role"],
        flat_no=doc.get("flat_no", ""),
        wing_no=doc.get("wing_no", ""),
        society_id=str(society_id) if society_id is not None else None,
        created_at=doc.get("created_at", now),
        updated_at=doc.get("updated_at", now),
    )


async def get_profile(user_id: str, db: AsyncIOMotorDatabase) -> UserResponse:
    oid = _parse_object_id(user_id)
    user = await db["users"].find_one({"_id": oid})
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return _to_user_response(user)


async def create_resident(
    body: ResidentCreate,
    society_id: str | None,
    db: AsyncIOMotorDatabase,
) -> UserResponse:
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Secretary is not assigned to a society",
        )
    society_oid = _parse_object_id(society_id, "society_id")
    now = datetime.now(timezone.utc)
    doc = {
        "name": body.name,
        "phone_number": body.phone_number.strip(),
        "is_phone_number_verified": False,
        "role": "resident",
        "flat_no": body.flat_no,
        "wing_no": body.wing_no,
        "society_id": society_oid,
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = await db["users"].insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Phone number already registered",
        )
    doc["_id"] = result.inserted_id
    return _to_user_response(doc)


async def list_residents(
    society_id: str | None,
    flat_no: str | None,
    wing_no: str | None,
    db: AsyncIOMotorDatabase,
) -> list[UserResponse]:
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Secretary is not assigned to a society",
        )
    society_oid = _parse_object_id(society_id, "society_id")
    query: dict = {"society_id": society_oid, "role": "resident"}
    if flat_no:
        query["flat_no"] = flat_no
    if wing_no:
        query["wing_no"] = wing_no

    cursor = db["users"].find(query)
    return [_to_user_response(doc) async for doc in cursor]


async def update_resident(
    user_id: str,
    body: ResidentUpdate,
    society_id: str | None,
    db: AsyncIOMotorDatabase,
) -> UserResponse:
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Secretary is not assigned to a society",
        )
    oid = _parse_object_id(user_id)
    society_oid = _parse_object_id(society_id, "society_id")
    updates = body.model_dump(exclude_unset=True)
    if "phone_number" in updates and updates["phone_number"] is not None:
        updates["phone_number"] = updates["phone_number"].strip()

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )

    updates["updated_at"] = datetime.now(timezone.utc)

    try:
        updated = await db["users"].find_one_and_update(
            {"_id": oid, "society_id": society_oid, "role": "resident"},
            {"$set": updates},
            return_document=True,
        )
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Phone number already registered",
        )

    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resident not found")
    return _to_user_response(updated)


async def delete_resident(
    user_id: str,
    society_id: str | None,
    db: AsyncIOMotorDatabase,
) -> None:
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Secretary is not assigned to a society",
        )
    oid = _parse_object_id(user_id)
    society_oid = _parse_object_id(society_id, "society_id")
    result = await db["users"].delete_one(
        {"_id": oid, "society_id": society_oid, "role": "resident"}
    )
    if result.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resident not found")
