from fastapi import APIRouter, Depends, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.controllers.announcement_controller import (
    create_announcement_controller,
    delete_announcement_controller,
    get_announcement_controller,
    list_announcements_controller,
    update_announcement_controller,
)
from app.core.database import get_db
from app.core.permissions import Permission, require_permission
from app.models.schemas import (
    AnnouncementCreate,
    AnnouncementPageResponse,
    AnnouncementResponse,
    AnnouncementUpdate,
)

router = APIRouter(prefix="/announcements", tags=["Announcements"])


@router.post("", response_model=AnnouncementResponse, status_code=status.HTTP_201_CREATED)
async def create_announcement(
    body: AnnouncementCreate,
    current_user: dict = Depends(require_permission(Permission.ANNOUNCEMENT_WRITE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await create_announcement_controller(body, current_user, db)


@router.get("", response_model=AnnouncementPageResponse)
async def list_announcements(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict = Depends(require_permission(Permission.ANNOUNCEMENT_READ)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await list_announcements_controller(cursor, limit, current_user, db)


@router.get("/{announcement_id}", response_model=AnnouncementResponse)
async def get_announcement(
    announcement_id: str,
    current_user: dict = Depends(require_permission(Permission.ANNOUNCEMENT_READ)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await get_announcement_controller(announcement_id, current_user, db)


@router.patch("/{announcement_id}", response_model=AnnouncementResponse)
async def update_announcement(
    announcement_id: str,
    body: AnnouncementUpdate,
    current_user: dict = Depends(require_permission(Permission.ANNOUNCEMENT_WRITE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await update_announcement_controller(announcement_id, body, current_user, db)


@router.delete("/{announcement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_announcement(
    announcement_id: str,
    current_user: dict = Depends(require_permission(Permission.ANNOUNCEMENT_WRITE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    await delete_announcement_controller(announcement_id, current_user, db)
