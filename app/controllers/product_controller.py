from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.schemas import ProductPageResponse
from app.services import product_service


async def list_products_controller(
    category: str | None,
    q: str | None,
    ids: str | None,
    cursor: str | None,
    limit: int,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ProductPageResponse:
    return await product_service.list_products(
        category,
        q,
        ids,
        cursor,
        limit,
        current_user,
        db,
    )
