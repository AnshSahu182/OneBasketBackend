import hashlib
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException, status

from app.core.config import settings


@dataclass(frozen=True)
class CloudinaryConfig:
    cloud_name: str
    api_key: str
    api_secret: str


def parse_cloudinary_url(cloudinary_url: str) -> CloudinaryConfig:
    """Parse a standard `cloudinary://<api_key>:<api_secret>@<cloud_name>` URL."""
    parsed = urlparse(cloudinary_url.strip())
    if parsed.scheme != "cloudinary" or not parsed.username or not parsed.password or not parsed.hostname:
        raise ValueError("Invalid CLOUDINARY_URL format")
    return CloudinaryConfig(
        cloud_name=parsed.hostname,
        api_key=parsed.username,
        api_secret=parsed.password,
    )


def _sign_params(params: dict[str, str], api_secret: str) -> str:
    to_sign = "&".join(f"{k}={params[k]}" for k in sorted(params))
    return hashlib.sha1(f"{to_sign}{api_secret}".encode("utf-8")).hexdigest()


async def upload_image_bytes(
    payload: bytes,
    *,
    folder: str,
    content_type: str = "image/jpeg",
    filename: str = "photo.jpg",
) -> dict[str, str]:
    """Upload raw image bytes to Cloudinary and return `secure_url` and `public_id`."""
    try:
        cfg = parse_cloudinary_url(settings.CLOUDINARY_URL)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    timestamp = str(int(time.time()))
    signed_params = {
        "folder": folder,
        "timestamp": timestamp,
    }
    signature = _sign_params(signed_params, cfg.api_secret)

    upload_url = f"https://api.cloudinary.com/v1_1/{cfg.cloud_name}/image/upload"
    form_data = {
        "api_key": cfg.api_key,
        "timestamp": timestamp,
        "folder": folder,
        "signature": signature,
    }
    files = {"file": (filename, payload, content_type)}

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(upload_url, data=form_data, files=files)

    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to upload image to Cloudinary",
        )

    body = resp.json()
    secure_url = body.get("secure_url")
    public_id = body.get("public_id")
    if not secure_url or not public_id:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unexpected response from Cloudinary",
        )
    return {"secure_url": secure_url, "public_id": public_id}


async def fetch_image_bytes(url: str) -> bytes:
    """Download image bytes from a Cloudinary URL."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url)

    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to fetch image from Cloudinary",
        )
    return resp.content
