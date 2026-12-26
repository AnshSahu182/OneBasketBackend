from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.schemas import (
    OrderPageResponse,
    OrderPlacementRequest,
    OrderQuoteRequest,
    OrderQuoteResponse,
    OrderResponse,
    OrderStatus,
)
from app.services import order_service


async def quote_order_controller(
    body: OrderQuoteRequest,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> OrderQuoteResponse:
    return await order_service.quote_order(body, current_user, db)


async def place_order_controller(
    idempotency_key: str | None,
    body: OrderPlacementRequest,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> OrderResponse:
    return await order_service.place_order(idempotency_key, body, current_user, db)


async def list_my_orders_controller(
    cursor: str | None,
    limit: int,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> OrderPageResponse:
    return await order_service.list_my_orders(cursor, limit, current_user, db)


async def list_society_orders_controller(
    order_status: OrderStatus | None,
    wing_no: str | None,
    flat_no: str | None,
    sort_by: str,
    cursor: str | None,
    limit: int,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> OrderPageResponse:
    return await order_service.list_society_orders(
        order_status,
        wing_no,
        flat_no,
        sort_by,
        cursor,
        limit,
        current_user,
        db,
    )


async def get_order_detail_controller(
    order_id: str,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> OrderResponse:
    return await order_service.get_order_detail(order_id, current_user, db)
