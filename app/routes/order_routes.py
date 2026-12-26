from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.controllers.order_controller import (
    get_order_detail_controller,
    list_my_orders_controller,
    list_society_orders_controller,
    place_order_controller,
    quote_order_controller,
)
from app.core.database import get_db
from app.core.permissions import Permission, require_permission
from app.models.schemas import (
    OrderPageResponse,
    OrderPlacementRequest,
    OrderQuoteRequest,
    OrderQuoteResponse,
    OrderResponse,
    OrderStatus,
)

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post("/quote", response_model=OrderQuoteResponse)
async def quote_order(
    body: OrderQuoteRequest,
    current_user: dict = Depends(require_permission(Permission.ORDER_CREATE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await quote_order_controller(body, current_user, db)


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def place_order(
    body: OrderPlacementRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: dict = Depends(require_permission(Permission.ORDER_CREATE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await place_order_controller(idempotency_key, body, current_user, db)


@router.get("/mine", response_model=OrderPageResponse)
async def list_my_orders(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict = Depends(require_permission(Permission.ORDER_READ_MINE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await list_my_orders_controller(cursor, limit, current_user, db)


@router.get("/society", response_model=OrderPageResponse)
async def list_society_orders(
    order_status: OrderStatus | None = Query(default=None, alias="status"),
    wing_no: str | None = Query(default=None),
    flat_no: str | None = Query(default=None),
    sort: Literal["newest", "wing"] = Query(default="newest"),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict = Depends(require_permission(Permission.ORDER_READ_SOCIETY)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await list_society_orders_controller(
        order_status,
        wing_no,
        flat_no,
        sort,
        cursor,
        limit,
        current_user,
        db,
    )


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order_detail(
    order_id: str,
    current_user: dict = Depends(require_permission(Permission.ORDER_READ_DETAIL)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await get_order_detail_controller(order_id, current_user, db)
