from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.schemas import (
    ComplaintCreate,
    ComplaintResponse,
    ComplaintStatusUpdate,
    ComplaintUpdate,
)
from app.services import complaint_service


async def create_complaint_controller(
    body: ComplaintCreate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ComplaintResponse:
    return await complaint_service.create_complaint(body, current_user, db)


async def list_complaints_controller(
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> list[ComplaintResponse]:
    return await complaint_service.list_complaints(current_user.get("society_id"), db)


async def update_own_complaint_controller(
    complaint_id: str,
    body: ComplaintUpdate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ComplaintResponse:
    return await complaint_service.update_own_complaint(complaint_id, body, current_user, db)


async def delete_own_complaint_controller(
    complaint_id: str,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> None:
    await complaint_service.delete_own_complaint(complaint_id, current_user, db)


async def update_complaint_status_controller(
    complaint_id: str,
    body: ComplaintStatusUpdate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ComplaintResponse:
    return await complaint_service.update_complaint_status(
        complaint_id,
        body,
        current_user.get("society_id"),
        db,
    )
