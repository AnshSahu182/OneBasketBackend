import re
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ASCENDING
from pymongo.errors import DuplicateKeyError

from app.core.pagination import build_next_cursor, parse_cursor
from app.models.schemas import (
    ResidentCreate,
    ResidentPageResponse,
    ResidentUpdate,
    UserResponse,
    UserSelfUpdate,
)


def _parse_object_id(value: str, label: str = "user_id") -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label}",
        )


def _to_user_response(doc: dict, society_name: str | None = None) -> UserResponse:
    society_id = doc.get("society_id")
    now = datetime.now(timezone.utc)
    gov_wings = doc.get("gov_wings", []) if doc.get("role") == "secretary" else []
    return UserResponse(
        id=str(doc["_id"]),
        name=doc["name"],
        phone_number=doc["phone_number"],
        is_phone_number_verified=doc.get("is_phone_number_verified", False),
        role=doc["role"],
        flat_no=doc.get("flat_no", ""),
        wing_no=doc.get("wing_no", ""),
        building=doc.get("building"),
        gov_wings=gov_wings,
        society_id=str(society_id) if society_id is not None else None,
        society_name=society_name,
        created_at=doc.get("created_at", now),
        updated_at=doc.get("updated_at", now),
    )


async def _get_society_name(
    society_id: ObjectId | str | None,
    db: AsyncIOMotorDatabase,
) -> str | None:
    if society_id is None:
        return None
    society_oid = society_id if isinstance(society_id, ObjectId) else _parse_object_id(society_id, "society_id")
    society = await db["societies"].find_one({"_id": society_oid}, {"name": 1})
    return society.get("name") if society else None


async def _get_governed_wings(user_id: str, db: AsyncIOMotorDatabase) -> list[str]:
    """Return governed wings for a secretary, or [] if governing the whole society."""
    oid = _parse_object_id(user_id)
    user = await db["users"].find_one({"_id": oid}, {"role": 1, "gov_wings": 1})
    if user and user.get("role") == "secretary":
        return user.get("gov_wings") or []
    return []


async def get_profile(user_id: str, db: AsyncIOMotorDatabase) -> UserResponse:
    oid = _parse_object_id(user_id)
    user = await db["users"].find_one({"_id": oid})
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    society_name = await _get_society_name(user.get("society_id"), db)
    return _to_user_response(user, society_name)


async def update_profile(
    user_id: str,
    body: UserSelfUpdate,
    db: AsyncIOMotorDatabase,
) -> UserResponse:
    oid = _parse_object_id(user_id)
    updated = await db["users"].find_one_and_update(
        {"_id": oid},
        {"$set": {"name": body.name, "updated_at": datetime.now(timezone.utc)}},
        return_document=True,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    society_name = await _get_society_name(updated.get("society_id"), db)
    return _to_user_response(updated, society_name)


async def create_resident(
    body: ResidentCreate,
    society_id: str | None,
    secretary_id: str,
    db: AsyncIOMotorDatabase,
) -> UserResponse:
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Secretary is not assigned to a society",
        )
    gov_wings = await _get_governed_wings(secretary_id, db)
    if gov_wings and body.wing_no not in gov_wings:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Secretary does not govern this wing",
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
        "building": body.building,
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
    society_name = await _get_society_name(society_oid, db)
    return _to_user_response(doc, society_name)


async def list_residents(
    society_id: str | None,
    secretary_id: str,
    search: str | None,
    flat_no: str | None,
    wing_no: str | None,
    cursor: str | None,
    limit: int,
    db: AsyncIOMotorDatabase,
) -> ResidentPageResponse:
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Secretary is not assigned to a society",
        )
    offset = parse_cursor(cursor)
    society_oid = _parse_object_id(society_id, "society_id")
    gov_wings = await _get_governed_wings(secretary_id, db)
    query: dict = {"society_id": society_oid, "role": "resident"}
    if flat_no:
        query["flat_no"] = flat_no
    if gov_wings:
        if wing_no:
            if wing_no not in gov_wings:
                return ResidentPageResponse(items=[], next_cursor=None)
            query["wing_no"] = wing_no
        else:
            query["wing_no"] = {"$in": gov_wings}
    elif wing_no:
        query["wing_no"] = wing_no

    if search:
        pattern = re.escape(search.strip())
        if pattern:
            regex = {"$regex": pattern, "$options": "i"}
            query["$or"] = [
                {"name": regex},
                {"flat_no": regex},
                {"phone_number": regex},
            ]

    society_name = await _get_society_name(society_oid, db)
    db_cursor = (
        db["users"]
        .find(query)
        .sort("_id", ASCENDING)
        .skip(offset)
        .limit(limit + 1)
    )
    docs = [doc async for doc in db_cursor]
    next_cursor = build_next_cursor(offset, limit, len(docs))
    items = [_to_user_response(doc, society_name) for doc in docs[:limit]]
    return ResidentPageResponse(items=items, next_cursor=next_cursor)


async def get_resident(
    user_id: str,
    society_id: str | None,
    secretary_id: str,
    db: AsyncIOMotorDatabase,
) -> UserResponse:
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Secretary is not assigned to a society",
        )
    oid = _parse_object_id(user_id)
    society_oid = _parse_object_id(society_id, "society_id")
    gov_wings = await _get_governed_wings(secretary_id, db)
    filter_query: dict = {"_id": oid, "society_id": society_oid, "role": "resident"}
    if gov_wings:
        filter_query["wing_no"] = {"$in": gov_wings}

    doc = await db["users"].find_one(filter_query)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resident not found")
    society_name = await _get_society_name(society_oid, db)
    return _to_user_response(doc, society_name)


async def update_resident(
    user_id: str,
    body: ResidentUpdate,
    society_id: str | None,
    secretary_id: str,
    db: AsyncIOMotorDatabase,
) -> UserResponse:
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Secretary is not assigned to a society",
        )
    oid = _parse_object_id(user_id)
    society_oid = _parse_object_id(society_id, "society_id")
    gov_wings = await _get_governed_wings(secretary_id, db)
    updates = body.model_dump(exclude_unset=True)
    if "phone_number" in updates and updates["phone_number"] is not None:
        updates["phone_number"] = updates["phone_number"].strip()

    if gov_wings and "wing_no" in updates and updates["wing_no"] not in gov_wings:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Secretary does not govern this wing",
        )

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )

    updates["updated_at"] = datetime.now(timezone.utc)
    filter_query: dict = {"_id": oid, "society_id": society_oid, "role": "resident"}
    if gov_wings:
        filter_query["wing_no"] = {"$in": gov_wings}

    try:
        updated = await db["users"].find_one_and_update(
            filter_query,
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
    society_name = await _get_society_name(society_oid, db)
    return _to_user_response(updated, society_name)


async def delete_resident(
    user_id: str,
    society_id: str | None,
    secretary_id: str,
    db: AsyncIOMotorDatabase,
) -> None:
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Secretary is not assigned to a society",
        )
    oid = _parse_object_id(user_id)
    society_oid = _parse_object_id(society_id, "society_id")
    gov_wings = await _get_governed_wings(secretary_id, db)
    filter_query: dict = {"_id": oid, "society_id": society_oid, "role": "resident"}
    if gov_wings:
        filter_query["wing_no"] = {"$in": gov_wings}

    result = await db["users"].delete_one(filter_query)
    if result.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resident not found")
