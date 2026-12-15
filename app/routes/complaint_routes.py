from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.controllers.complaint_controller import (
    create_complaint_controller,
    delete_own_complaint_controller,
    list_complaints_controller,
    update_complaint_status_controller,
    update_own_complaint_controller,
)
from app.core.database import get_db
from app.core.permissions import Permission, require_permission
from app.models.schemas import (
    ComplaintCreate,
    ComplaintResponse,
    ComplaintStatusUpdate,
    ComplaintUpdate,
)

router = APIRouter(prefix="/complaints", tags=["Complaints"])


@router.post("", response_model=ComplaintResponse, status_code=status.HTTP_201_CREATED)
async def create_complaint(
    body: ComplaintCreate,
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_CREATE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await create_complaint_controller(body, current_user, db)


@router.get("", response_model=list[ComplaintResponse])
async def list_complaints(
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_READ_ALL)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await list_complaints_controller(current_user, db)


@router.patch("/{complaint_id}", response_model=ComplaintResponse)
async def update_own_complaint(
    complaint_id: str,
    body: ComplaintUpdate,
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_UPDATE_OWN)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await update_own_complaint_controller(complaint_id, body, current_user, db)


@router.delete("/{complaint_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_own_complaint(
    complaint_id: str,
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_DELETE_OWN)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    await delete_own_complaint_controller(complaint_id, current_user, db)


@router.patch("/{complaint_id}/status", response_model=ComplaintResponse)
async def update_complaint_status(
    complaint_id: str,
    body: ComplaintStatusUpdate,
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_RESOLVE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await update_complaint_status_controller(complaint_id, body, current_user, db)
