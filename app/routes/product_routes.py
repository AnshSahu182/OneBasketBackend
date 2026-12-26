from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.controllers.product_controller import list_products_controller
from app.core.database import get_db
from app.core.permissions import Permission, require_permission
from app.models.schemas import ProductPageResponse

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("", response_model=ProductPageResponse)
async def list_products(
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    ids: str | None = Query(default=None),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict = Depends(require_permission(Permission.PRODUCT_READ)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await list_products_controller(category, q, ids, cursor, limit, current_user, db)
