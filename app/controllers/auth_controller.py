from fastapi import Response
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.schemas import OTPRequest, OTPSendResponse, TokenResponse
from app.services import auth_service


def _set_token_headers(response: Response, tokens: TokenResponse) -> None:
    response.headers["Authorization"] = f"Bearer {tokens.access_token}"
    response.headers["X-Refresh-Token"] = tokens.refresh_token
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


async def unified_otp_controller(
    body: OTPRequest,
    response: Response,
    db: AsyncIOMotorDatabase,
) -> OTPSendResponse | TokenResponse:
    result = await auth_service.handle_otp(body, db)
    if isinstance(result, TokenResponse):
        _set_token_headers(response, result)
    return result


async def refresh_token_controller(
    refresh_token: str,
    response: Response,
    db: AsyncIOMotorDatabase,
) -> TokenResponse:
    result = await auth_service.refresh_tokens(refresh_token, db)
    _set_token_headers(response, result)
    return result


async def logout_controller(
    refresh_token: str,
    db: AsyncIOMotorDatabase,
) -> None:
    await auth_service.logout_user(refresh_token, db)
