from collections.abc import Callable
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.schemas import (
    ComplaintCreate,
    ComplaintMinePageResponse,
    ComplaintPhotoPresignRequest,
    ComplaintPhotoPresignResponse,
    ComplaintResponse,
    ComplaintState,
    ComplaintStatusUpdate,
    ComplaintSubmissionCreate,
    ComplaintTransitionRequest,
    ComplaintUpdate,
    ExtendedComplaintResponse,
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
    return await complaint_service.list_complaints(current_user, db)


async def list_my_complaints_controller(
    status_filter: ComplaintState | None,
    cursor: str | None,
    limit: int,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ComplaintMinePageResponse:
    return await complaint_service.list_my_complaints(
        status_filter,
        cursor,
        limit,
        current_user,
        db,
    )


async def list_workflow_complaints_controller(
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> list[ExtendedComplaintResponse]:
    return await complaint_service.list_workflow_complaints(current_user, db)


async def get_complaint_detail_controller(
    complaint_id: str,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ExtendedComplaintResponse:
    return await complaint_service.get_complaint_detail(complaint_id, current_user, db)


async def create_photo_upload_controller(
    body: ComplaintPhotoPresignRequest,
    upload_url_builder: Callable[[str], str],
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ComplaintPhotoPresignResponse:
    return await complaint_service.create_photo_upload(
        body,
        upload_url_builder,
        current_user,
        db,
    )


async def upload_photo_bytes_controller(
    upload_token: str,
    content_type: str | None,
    payload: bytes,
    db: AsyncIOMotorDatabase,
) -> None:
    await complaint_service.upload_photo_bytes(upload_token, content_type, payload, db)


async def get_photo_bytes_controller(
    photo_key: str,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> bytes:
    return await complaint_service.get_photo_bytes(photo_key, current_user, db)


async def submit_complaint_controller(
    body: ComplaintSubmissionCreate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ExtendedComplaintResponse:
    return await complaint_service.submit_complaint(body, current_user, db)


async def transition_complaint_controller(
    complaint_id: str,
    body: ComplaintTransitionRequest,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> ExtendedComplaintResponse:
    return await complaint_service.transition_complaint(
        complaint_id,
        body,
        current_user,
        db,
    )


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
