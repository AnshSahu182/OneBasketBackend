from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.controllers.announcement_controller import (
    create_announcement_controller,
    delete_announcement_controller,
    list_announcements_controller,
    update_announcement_controller,
)
from app.core.database import get_db
from app.core.permissions import Permission, require_permission
from app.models.schemas import AnnouncementCreate, AnnouncementResponse, AnnouncementUpdate

router = APIRouter(prefix="/announcements", tags=["Announcements"])


@router.post("", response_model=AnnouncementResponse, status_code=status.HTTP_201_CREATED)
async def create_announcement(
    body: AnnouncementCreate,
    current_user: dict = Depends(require_permission(Permission.ANNOUNCEMENT_WRITE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await create_announcement_controller(body, current_user, db)


@router.get("", response_model=list[AnnouncementResponse])
async def list_announcements(
    current_user: dict = Depends(require_permission(Permission.ANNOUNCEMENT_READ)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await list_announcements_controller(current_user, db)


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
