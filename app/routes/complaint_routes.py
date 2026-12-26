from fastapi import APIRouter, Depends, Query, Request, Response, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.controllers.complaint_controller import (
    create_complaint_controller,
    create_photo_upload_controller,
    delete_own_complaint_controller,
    get_complaint_detail_controller,
    get_photo_bytes_controller,
    list_complaints_controller,
    list_my_complaints_controller,
    list_workflow_complaints_controller,
    submit_complaint_controller,
    transition_complaint_controller,
    update_complaint_status_controller,
    update_own_complaint_controller,
    upload_photo_bytes_controller,
)
from app.core.database import get_db
from app.core.permissions import Permission, require_permission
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


@router.get("/mine", response_model=ComplaintMinePageResponse)
async def list_my_complaints(
    status_filter: ComplaintState | None = Query(default=None, alias="status"),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_READ_ALL)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await list_my_complaints_controller(status_filter, cursor, limit, current_user, db)


@router.get("/workflow", response_model=list[ExtendedComplaintResponse])
async def list_workflow_complaints(
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_READ_ALL)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await list_workflow_complaints_controller(current_user, db)


@router.post("/photos", response_model=ComplaintPhotoPresignResponse, status_code=status.HTTP_201_CREATED)
async def create_photo_upload(
    body: ComplaintPhotoPresignRequest,
    request: Request,
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_CREATE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    def _build_url(token: str) -> str:
        return str(request.url_for("upload_complaint_photo", upload_token=token))

    return await create_photo_upload_controller(body, _build_url, current_user, db)


@router.put(
    "/photos/upload/{upload_token}",
    name="upload_complaint_photo",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def upload_complaint_photo(
    upload_token: str,
    request: Request,
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    payload = await request.body()
    await upload_photo_bytes_controller(
        upload_token,
        request.headers.get("content-type"),
        payload,
        db,
    )


@router.get("/photos/{photo_key:path}")
async def get_complaint_photo(
    photo_key: str,
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_READ_ALL)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    data = await get_photo_bytes_controller(photo_key, current_user, db)
    return Response(content=data, media_type="image/jpeg")


@router.post("/submissions", response_model=ExtendedComplaintResponse, status_code=status.HTTP_201_CREATED)
async def submit_complaint(
    body: ComplaintSubmissionCreate,
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_CREATE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await submit_complaint_controller(body, current_user, db)


@router.get("/{complaint_id}", response_model=ExtendedComplaintResponse)
async def get_complaint_detail(
    complaint_id: str,
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_READ_ALL)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await get_complaint_detail_controller(complaint_id, current_user, db)


@router.post("/{complaint_id}/transitions", response_model=ExtendedComplaintResponse)
async def transition_complaint(
    complaint_id: str,
    body: ComplaintTransitionRequest,
    current_user: dict = Depends(require_permission(Permission.COMPLAINT_RESOLVE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await transition_complaint_controller(complaint_id, body, current_user, db)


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
