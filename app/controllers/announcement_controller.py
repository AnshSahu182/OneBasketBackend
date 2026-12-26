from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.schemas import (
    AnnouncementCreate,
    AnnouncementPageResponse,
    AnnouncementResponse,
    AnnouncementUpdate,
)
from app.services import announcement_service


async def create_announcement_controller(
    body: AnnouncementCreate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> AnnouncementResponse:
    return await announcement_service.create_announcement(body, current_user, db)


async def list_announcements_controller(
    cursor: str | None,
    limit: int,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> AnnouncementPageResponse:
    return await announcement_service.list_announcements(
        current_user.get("society_id"),
        cursor,
        limit,
        db,
    )


async def get_announcement_controller(
    announcement_id: str,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> AnnouncementResponse:
    return await announcement_service.get_announcement(
        announcement_id,
        current_user.get("society_id"),
        db,
    )


async def update_announcement_controller(
    announcement_id: str,
    body: AnnouncementUpdate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> AnnouncementResponse:
    return await announcement_service.update_announcement(
        announcement_id,
        body,
        current_user.get("society_id"),
        db,
    )


async def delete_announcement_controller(
    announcement_id: str,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> None:
    await announcement_service.delete_announcement(
        announcement_id,
        current_user.get("society_id"),
        db,
    )
