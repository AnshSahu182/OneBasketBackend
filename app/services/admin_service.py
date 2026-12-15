import csv
import io
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.models.schemas import SocietyCreate, SocietyResponse


def _parse_object_id(value: str, label: str = "ID") -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label}",
        )


async def create_society(body: SocietyCreate, db: AsyncIOMotorDatabase) -> SocietyResponse:
    now = datetime.now(timezone.utc)
    doc = {
        "name": body.name,
        "address": body.address,
        "city": body.city,
        "state": body.state,
        "country": body.country,
        "pincode": body.pincode,
        "created_at": now,
        "updated_at": now,
    }
    result = await db["societies"].insert_one(doc)
    return SocietyResponse(
        society_id=str(result.inserted_id),
        name=doc["name"],
        address=doc["address"],
        city=doc["city"],
        state=doc["state"],
        country=doc["country"],
        pincode=doc["pincode"],
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


async def upload_users_csv(
    society_id: str,
    file: UploadFile,
    db: AsyncIOMotorDatabase,
) -> dict:
    oid = _parse_object_id(society_id, "society_id")
    society = await db["societies"].find_one({"_id": oid})
    if society is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Society not found",
        )

    raw_bytes = await file.read()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file must be UTF-8 encoded",
        )

    reader = csv.DictReader(io.StringIO(text))
    required_cols = {"name", "phone_number", "role", "flat_no", "wing_no"}
    if not reader.fieldnames or not required_cols.issubset(set(reader.fieldnames)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"CSV must contain columns: {', '.join(sorted(required_cols))}",
        )

    inserted = 0
    skipped_duplicates: list[str] = []
    errors: list[dict] = []

    for row_num, row in enumerate(reader, start=2):
        name = (row.get("name") or "").strip()
        phone = (row.get("phone_number") or "").strip()
        role = (row.get("role") or "").strip().lower()
        flat_no = (row.get("flat_no") or "").strip()
        wing_no = (row.get("wing_no") or "").strip()

        if not name or not (phone.isdigit() and len(phone) == 10) or role not in ("secretary", "resident"):
            errors.append({"row": row_num, "error": "Invalid name, phone_number (must be 10 digits), or role"})
            continue

        now = datetime.now(timezone.utc)
        doc = {
            "name": name,
            "phone_number": phone,
            "is_phone_number_verified": False,
            "role": role,
            "flat_no": flat_no,
            "wing_no": wing_no,
            "society_id": oid,
            "created_at": now,
            "updated_at": now,
        }
        try:
            await db["users"].insert_one(doc)
            inserted += 1
        except DuplicateKeyError:
            skipped_duplicates.append(phone)

    return {
        "society_id": society_id,
        "inserted": inserted,
        "skipped_duplicates": skipped_duplicates,
        "errors": errors,
    }
