from fastapi import APIRouter, Depends, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.controllers.user_controller import (
    create_resident_controller,
    delete_resident_controller,
    get_my_profile_controller,
    get_resident_controller,
    list_residents_controller,
    update_my_profile_controller,
    update_resident_controller,
)
from app.core.database import get_db
from app.core.permissions import Permission, require_permission
from app.models.schemas import (
    ResidentCreate,
    ResidentPageResponse,
    ResidentUpdate,
    UserResponse,
    UserSelfUpdate,
)

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
async def get_my_profile(
    current_user: dict = Depends(require_permission(Permission.PROFILE_READ)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await get_my_profile_controller(current_user, db)


@router.patch("/me", response_model=UserResponse)
async def update_my_profile(
    body: UserSelfUpdate,
    current_user: dict = Depends(require_permission(Permission.PROFILE_UPDATE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await update_my_profile_controller(body, current_user, db)


@router.post("/residents", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_resident(
    body: ResidentCreate,
    current_user: dict = Depends(require_permission(Permission.RESIDENT_CRUD)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await create_resident_controller(body, current_user, db)


@router.get("/residents", response_model=ResidentPageResponse)
async def list_residents(
    search: str | None = Query(default=None),
    flat_no: str | None = Query(default=None),
    wing_no: str | None = Query(default=None),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict = Depends(require_permission(Permission.RESIDENT_CRUD)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await list_residents_controller(search, flat_no, wing_no, cursor, limit, current_user, db)


@router.get("/residents/{user_id}", response_model=UserResponse)
async def get_resident(
    user_id: str,
    current_user: dict = Depends(require_permission(Permission.RESIDENT_CRUD)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await get_resident_controller(user_id, current_user, db)


@router.patch("/residents/{user_id}", response_model=UserResponse)
async def update_resident(
    user_id: str,
    body: ResidentUpdate,
    current_user: dict = Depends(require_permission(Permission.RESIDENT_CRUD)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await update_resident_controller(user_id, body, current_user, db)


@router.delete("/residents/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resident(
    user_id: str,
    current_user: dict = Depends(require_permission(Permission.RESIDENT_CRUD)),
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    await delete_resident_controller(user_id, current_user, db)
