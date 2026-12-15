from fastapi import APIRouter, Depends, Response
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.controllers.auth_controller import (
    refresh_token_controller,
    unified_otp_controller,
)
from app.core.database import get_db
from app.models.schemas import (
    OTPRequest,
    OTPSendResponse,
    RefreshTokenRequest,
    TokenResponse,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/otp", response_model=OTPSendResponse | TokenResponse)
async def unified_otp(
    body: OTPRequest,
    response: Response,
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await unified_otp_controller(body, response, db)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    body: RefreshTokenRequest,
    response: Response,
    db: AsyncIOMotorDatabase = Depends(get_db),
):
    return await refresh_token_controller(body.refresh_token, response, db)
