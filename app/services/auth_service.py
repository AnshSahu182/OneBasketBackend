from datetime import datetime, timedelta, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    is_token_expiring_soon,
)
from app.models.schemas import OTPRequest, OTPSendResponse, TokenResponse


def _get_or_rotate_refresh_token(user: dict) -> str:
    existing = user.get("refresh_token")
    if existing:
        payload = decode_refresh_token(existing)
        if payload is not None and not is_token_expiring_soon(payload):
            return existing
    return create_refresh_token(user)


async def handle_otp(body: OTPRequest, db: AsyncIOMotorDatabase) -> OTPSendResponse | TokenResponse:
    phone = body.phone_number.strip()
    user = await db["users"].find_one({"phone_number": phone})
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not registered. Contact Admin or Secretary.",
        )

    now = datetime.now(timezone.utc)

    if body.action in ("send", "refresh"):
        expires_at = now + timedelta(seconds=settings.OTP_EXPIRE_SECONDS)
        await db["otp_sessions"].update_one(
            {"phone_number": phone},
            {"$set": {"phone_number": phone, "created_at": now, "expires_at": expires_at}},
            upsert=True,
        )
        return OTPSendResponse(
            message="OTP sent",
            expires_in=settings.OTP_EXPIRE_SECONDS,
        )

    session = await db["otp_sessions"].find_one({"phone_number": phone})
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active OTP session. Please request an OTP first.",
        )

    expires_at = session["expires_at"]
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if now > expires_at:
        await db["otp_sessions"].delete_one({"phone_number": phone})
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP session expired. Please request a new OTP.",
        )

    if not body.otp or body.otp != settings.MASTER_OTP:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid OTP",
        )

    access_token = create_access_token(user)
    refresh_token = _get_or_rotate_refresh_token(user)

    updates: dict = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "updated_at": now,
    }
    if not user.get("is_phone_number_verified", False):
        updates["is_phone_number_verified"] = True

    await db["users"].update_one({"_id": user["_id"]}, {"$set": updates})
    await db["otp_sessions"].delete_one({"phone_number": phone})

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


async def refresh_tokens(refresh_token: str, db: AsyncIOMotorDatabase) -> TokenResponse:
    payload = decode_refresh_token(refresh_token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    user_id = payload.get("sub")
    try:
        oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token subject",
        )

    user = await db["users"].find_one({"_id": oid})
    if user is None or user.get("refresh_token") != refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token revoked or not found",
        )

    new_access_token = create_access_token(user)
    new_refresh_token = (
        create_refresh_token(user) if is_token_expiring_soon(payload) else refresh_token
    )

    await db["users"].update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "access_token": new_access_token,
                "refresh_token": new_refresh_token,
                "updated_at": datetime.now(timezone.utc),
            }
        },
    )

    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


async def logout_user(refresh_token: str, db: AsyncIOMotorDatabase) -> None:
    """Revoke the given refresh token server-side if valid and active."""
    payload = decode_refresh_token(refresh_token)
    if payload is None:
        return

    user_id = payload.get("sub")
    try:
        oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return

    await db["users"].update_one(
        {"_id": oid, "refresh_token": refresh_token},
        {"$set": {"refresh_token": None, "access_token": None, "updated_at": datetime.now(timezone.utc)}},
    )
