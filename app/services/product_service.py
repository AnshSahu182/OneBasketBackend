import re

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ASCENDING

from app.core.pagination import build_next_cursor, parse_cursor
from app.models.schemas import ProductPageResponse, ProductResponse


def _to_product_response(doc: dict) -> ProductResponse:
    return ProductResponse(
        id=str(doc.get("id") or doc["_id"]),
        name=doc["name"],
        category=doc["category"],
        image_url=doc.get("image_url"),
        unit=doc["unit"],
        price_paise=int(doc["price_paise"]),
        available=bool(doc.get("available", True)),
        max_quantity=int(doc.get("max_quantity", 1)),
    )


def build_product_id_filter(raw_ids: list[str]) -> dict:
    """Match products by either string `id` field or MongoDB `_id`."""
    object_ids: list[ObjectId] = []
    for item in raw_ids:
        try:
            object_ids.append(ObjectId(item))
        except (InvalidId, TypeError):
            pass
    clauses: list[dict] = [{"id": {"$in": raw_ids}}]
    if object_ids:
        clauses.append({"_id": {"$in": object_ids}})
    return {"$or": clauses}


def _society_catalogue_filter(society_id: str | None) -> dict:
    if not society_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not assigned to a society",
        )
    return {"$or": [{"society_id": society_id}, {"society_id": None}, {"society_id": {"$exists": False}}]}


async def list_products(
    category: str | None,
    q: str | None,
    ids: str | None,
    cursor: str | None,
    limit: int,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ProductPageResponse:
    offset = parse_cursor(cursor)
    base_filter = _society_catalogue_filter(current_user.get("society_id"))

    all_categories = await db["products"].distinct("category", base_filter)
    categories = sorted(c for c in all_categories if isinstance(c, str) and c)

    and_clauses: list[dict] = [base_filter]
    if ids is not None:
        id_list = [part.strip() for part in ids.split(",") if part.strip()]
        if not id_list:
            return ProductPageResponse(items=[], next_cursor=None, categories=categories)
        and_clauses.append(build_product_id_filter(id_list))
    if category:
        and_clauses.append({"category": category})
    if q:
        pattern = re.escape(q.strip())
        if pattern:
            and_clauses.append({"name": {"$regex": pattern, "$options": "i"}})

    query: dict = and_clauses[0] if len(and_clauses) == 1 else {"$and": and_clauses}
    db_cursor = (
        db["products"]
        .find(query)
        .sort([("category", ASCENDING), ("name", ASCENDING), ("_id", ASCENDING)])
        .skip(offset)
        .limit(limit + 1)
    )
    docs = [doc async for doc in db_cursor]
    next_cursor = build_next_cursor(offset, limit, len(docs))
    items = [_to_product_response(doc) for doc in docs[:limit]]
    return ProductPageResponse(items=items, next_cursor=next_cursor, categories=categories)
