from fastapi import UploadFile
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.schemas import SocietyCreate, SocietyResponse
from app.services import admin_service


async def create_society_controller(
    body: SocietyCreate,
    db: AsyncIOMotorDatabase,
) -> SocietyResponse:
    return await admin_service.create_society(body, db)


async def upload_users_csv_controller(
    society_id: str,
    file: UploadFile,
    db: AsyncIOMotorDatabase,
) -> dict:
    return await admin_service.upload_users_csv(society_id, file, db)
