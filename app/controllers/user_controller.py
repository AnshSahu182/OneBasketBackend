from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.schemas import ResidentCreate, ResidentUpdate, UserResponse
from app.services import user_service


async def get_my_profile_controller(
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> UserResponse:
    return await user_service.get_profile(current_user["_id"], db)


async def create_resident_controller(
    body: ResidentCreate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> UserResponse:
    return await user_service.create_resident(
        body,
        current_user.get("society_id"),
        current_user["_id"],
        db,
    )


async def list_residents_controller(
    flat_no: str | None,
    wing_no: str | None,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> list[UserResponse]:
    return await user_service.list_residents(
        current_user.get("society_id"),
        current_user["_id"],
        flat_no,
        wing_no,
        db,
    )


async def update_resident_controller(
    user_id: str,
    body: ResidentUpdate,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> UserResponse:
    return await user_service.update_resident(
        user_id,
        body,
        current_user.get("society_id"),
        current_user["_id"],
        db,
    )


async def delete_resident_controller(
    user_id: str,
    current_user: dict,
    db: AsyncIOMotorDatabase,
) -> None:
    await user_service.delete_resident(
        user_id,
        current_user.get("society_id"),
        current_user["_id"],
        db,
    )
