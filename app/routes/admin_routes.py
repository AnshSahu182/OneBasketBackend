from fastapi import APIRouter, Depends, File, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.controllers.admin_controller import (
    create_society_controller,
    upload_users_csv_controller,
)
from app.core.database import get_db
from app.core.permissions import Permission, require_permission
from app.models.schemas import SocietyCreate, SocietyResponse

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.post("/societies", response_model=SocietyResponse, status_code=status.HTTP_201_CREATED)
async def create_society(
    body: SocietyCreate,
    _current_user: dict = Depends(require_permission(Permission.SOCIETY_CREATE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await create_society_controller(body, db)


@router.post("/societies/{society_id}/upload-csv")
async def upload_users_csv(
    society_id: str,
    file: UploadFile = File(...),
    _current_user: dict = Depends(require_permission(Permission.USERS_BULK_UPLOAD)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await upload_users_csv_controller(society_id, file, db)
