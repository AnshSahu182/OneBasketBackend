import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError

from app.core.pagination import build_next_cursor, parse_cursor
from app.models.schemas import (
    OrderHistoryEvent,
    OrderItemInput,
    OrderLineResponse,
    OrderPageResponse,
    OrderPlacementRequest,
    OrderQuoteRequest,
    OrderQuoteResponse,
    OrderResponse,
    OrderStatus,
)
from app.services.product_service import build_product_id_filter


def _parse_object_id(value: str, label: str = "order ID") -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label}",
        )


def _require_society_id(current_user: dict) -> str:
    society_id = current_user.get("society_id")
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not assigned to a society",
        )
    return society_id


def _validate_idempotency_key(raw_key: str | None) -> str:
    if not raw_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Missing Idempotency-Key header",
        )
    try:
        return str(UUID(raw_key))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Idempotency-Key must be a valid UUID",
        )


def _payload_hash(body: OrderPlacementRequest) -> str:
    canonical = json.dumps(body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _natural_sort_key(value: str) -> list[tuple[int, int | str]]:
    parts = re.split(r"(\d+)", value.strip())
    key: list[tuple[int, int | str]] = []
    for part in parts:
        if not part:
            continue
        if part.isdigit():
            key.append((0, int(part)))
        else:
            key.append((1, part.lower()))
    return key


def _wing_order_sort_key(
    doc: dict[str, Any],
) -> tuple[list[tuple[int, int | str]], list[tuple[int, int | str]], float, str]:
    created_at: datetime = doc["created_at"]
    return (
        _natural_sort_key(str(doc.get("wing_no", ""))),
        _natural_sort_key(str(doc.get("flat_no", ""))),
        -created_at.timestamp(),
        str(doc["_id"]),
    )


def _to_order_response(doc: dict[str, Any]) -> OrderResponse:
    return OrderResponse(
        id=str(doc["_id"]),
        resident_id=doc["resident_id"],
        society_id=doc["society_id"],
        wing_no=doc["wing_no"],
        flat_no=doc["flat_no"],
        delivery_note=doc.get("delivery_note"),
        payment_method=doc["payment_method"],
        items=[OrderLineResponse(**line) for line in doc["items"]],
        total_paise=int(doc["total_paise"]),
        status=doc["status"],
        created_at=doc["created_at"],
        history=[OrderHistoryEvent(**ev) for ev in doc["history"]],
    )


async def _price_order_items(
    items: list[OrderItemInput],
    society_id: str,
    db: AsyncIOMotorDatabase,
) -> tuple[list[OrderLineResponse], int]:
    product_ids = [item.product_id for item in items]
    catalogue_scope = {
        "$or": [
            {"society_id": society_id},
            {"society_id": None},
            {"society_id": {"$exists": False}},
        ]
    }
    query = {"$and": [catalogue_scope, build_product_id_filter(product_ids)]}
    products_by_id: dict[str, dict] = {}
    async for doc in db["products"].find(query):
        if doc.get("id"):
            products_by_id[str(doc["id"])] = doc
        products_by_id[str(doc["_id"])] = doc

    lines: list[OrderLineResponse] = []
    total_paise = 0

    for item in items:
        product = products_by_id.get(item.product_id)
        if product is None or not product.get("available", True):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Product unavailable: {item.product_id}",
            )
        max_qty = int(product.get("max_quantity", 1))
        if item.quantity < 1 or item.quantity > max_qty:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Quantity for {item.product_id} must be between 1 and {max_qty}",
            )
        price_paise = int(product["price_paise"])
        line_total = price_paise * item.quantity
        total_paise += line_total
        lines.append(
            OrderLineResponse(
                product_id=item.product_id,
                quantity=item.quantity,
                name=product["name"],
                unit=product["unit"],
                price_paise=price_paise,
                line_total_paise=line_total,
            )
        )

    return lines, total_paise


async def quote_order(
    body: OrderQuoteRequest,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> OrderQuoteResponse:
    society_id = _require_society_id(current_user)
    lines, total_paise = await _price_order_items(body.items, society_id, db)
    return OrderQuoteResponse(items=lines, total_paise=total_paise)


async def place_order(
    idempotency_key_raw: str | None,
    body: OrderPlacementRequest,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> OrderResponse:
    idempotency_key = _validate_idempotency_key(idempotency_key_raw)
    society_id = _require_society_id(current_user)
    resident_id = current_user["_id"]
    req_hash = _payload_hash(body)
    now = datetime.now(timezone.utc)

    claim_filter = {
        "society_id": society_id,
        "resident_id": resident_id,
        "key": idempotency_key,
    }
    try:
        await db["order_idempotency"].insert_one(
            {
                **claim_filter,
                "payload_hash": req_hash,
                "status": "in_progress",
                "order": None,
                "created_at": now,
            }
        )
    except DuplicateKeyError:
        existing = await db["order_idempotency"].find_one(claim_filter)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Concurrent idempotency conflict",
            )
        if existing["payload_hash"] != req_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key reused with a different payload",
            )
        if existing.get("status") == "completed" and existing.get("order"):
            return OrderResponse(**existing["order"])
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order placement with this Idempotency-Key is already in progress",
        )

    try:
        resident_oid = _parse_object_id(resident_id, "user ID")
        resident = await db["users"].find_one({"_id": resident_oid})
        if resident is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resident not found")

        flat_no = (resident.get("flat_no") or "").strip()
        wing_no = (resident.get("wing_no") or "").strip()
        if not flat_no:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Resident flat_no must be non-empty to place an order",
            )

        lines, total_paise = await _price_order_items(body.items, society_id, db)

        order_doc = {
            "resident_id": resident_id,
            "society_id": society_id,
            "wing_no": wing_no,
            "flat_no": flat_no,
            "delivery_note": body.delivery_note,
            "payment_method": body.payment_method,
            "items": [line.model_dump() for line in lines],
            "total_paise": total_paise,
            "status": "placed",
            "created_at": now,
            "history": [{"status": "placed", "at": now}],
        }
        result = await db["orders"].insert_one(order_doc)
        order_doc["_id"] = result.inserted_id
        order_response = _to_order_response(order_doc)

        await db["order_idempotency"].update_one(
            claim_filter,
            {
                "$set": {
                    "status": "completed",
                    "order": order_response.model_dump(mode="json"),
                    "completed_at": datetime.now(timezone.utc),
                }
            },
        )
        return order_response
    except Exception:
        await db["order_idempotency"].delete_one({**claim_filter, "status": "in_progress"})
        raise


async def list_my_orders(
    cursor: str | None,
    limit: int,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> OrderPageResponse:
    society_id = _require_society_id(current_user)
    offset = parse_cursor(cursor)
    query = {"society_id": society_id, "resident_id": current_user["_id"]}
    db_cursor = (
        db["orders"]
        .find(query)
        .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
        .skip(offset)
        .limit(limit + 1)
    )
    docs = [doc async for doc in db_cursor]
    next_cursor = build_next_cursor(offset, limit, len(docs))
    items = [_to_order_response(doc) for doc in docs[:limit]]
    return OrderPageResponse(items=items, next_cursor=next_cursor)


async def list_society_orders(
    order_status: OrderStatus | None,
    wing_no: str | None,
    flat_no: str | None,
    sort_by: str,
    cursor: str | None,
    limit: int,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> OrderPageResponse:
    society_id = _require_society_id(current_user)
    offset = parse_cursor(cursor)

    secretary_oid = _parse_object_id(current_user["_id"], "user ID")
    secretary = await db["users"].find_one({"_id": secretary_oid}, {"gov_wings": 1})
    gov_wings = (secretary.get("gov_wings") or []) if secretary else []

    query: dict = {"society_id": society_id}
    if order_status is not None:
        query["status"] = order_status

    if gov_wings:
        if wing_no:
            if wing_no not in gov_wings:
                return OrderPageResponse(items=[], next_cursor=None)
            query["wing_no"] = wing_no
        else:
            query["wing_no"] = {"$in": gov_wings}
    elif wing_no:
        query["wing_no"] = wing_no

    if flat_no:
        pattern = re.escape(flat_no.strip())
        if pattern:
            query["flat_no"] = {"$regex": pattern, "$options": "i"}

    if sort_by == "wing":
        docs: list[dict[str, Any]] = [doc async for doc in db["orders"].find(query)]
        docs.sort(key=_wing_order_sort_key)
        page_docs = docs[offset : offset + limit + 1]
    else:
        db_cursor = (
            db["orders"]
            .find(query)
            .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
            .skip(offset)
            .limit(limit + 1)
        )
        page_docs = [doc async for doc in db_cursor]

    next_cursor = build_next_cursor(offset, limit, len(page_docs))
    items = [_to_order_response(doc) for doc in page_docs[:limit]]
    return OrderPageResponse(items=items, next_cursor=next_cursor)


async def get_order_detail(
    order_id: str,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> OrderResponse:
    oid = _parse_object_id(order_id)
    society_id = _require_society_id(current_user)
    query: dict = {"_id": oid, "society_id": society_id}

    if current_user.get("role") == "resident":
        query["resident_id"] = current_user["_id"]
    elif current_user.get("role") == "secretary":
        secretary_oid = _parse_object_id(current_user["_id"], "user ID")
        secretary = await db["users"].find_one({"_id": secretary_oid}, {"gov_wings": 1})
        gov_wings = (secretary.get("gov_wings") or []) if secretary else []
        if gov_wings:
            query["wing_no"] = {"$in": gov_wings}

    doc = await db["orders"].find_one(query)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return _to_order_response(doc)
