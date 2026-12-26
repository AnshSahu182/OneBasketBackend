from collections.abc import Callable
from enum import Enum
from typing import Any

from fastapi import Depends, HTTPException, status

from app.core.security import get_current_user


class Role(str, Enum):
    ADMIN = "admin"
    SECRETARY = "secretary"
    RESIDENT = "resident"


class Permission(str, Enum):
    SOCIETY_CREATE = "society:create"
    USERS_BULK_UPLOAD = "users:bulk_upload"

    RESIDENT_CRUD = "resident:crud"
    PROFILE_READ = "profile:read"
    PROFILE_UPDATE = "profile:update"

    ANNOUNCEMENT_WRITE = "announcement:write"
    ANNOUNCEMENT_READ = "announcement:read"

    COMPLAINT_CREATE = "complaint:create"
    COMPLAINT_READ_ALL = "complaint:read_all"
    COMPLAINT_UPDATE_OWN = "complaint:update_own"
    COMPLAINT_DELETE_OWN = "complaint:delete_own"
    COMPLAINT_RESOLVE = "complaint:resolve"

    PRODUCT_READ = "product:read"
    ORDER_CREATE = "order:create"
    ORDER_READ_MINE = "order:read_mine"
    ORDER_READ_SOCIETY = "order:read_society"
    ORDER_READ_DETAIL = "order:read_detail"


ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.ADMIN: {
        Permission.SOCIETY_CREATE,
        Permission.USERS_BULK_UPLOAD,
        Permission.PROFILE_READ,
        Permission.PROFILE_UPDATE,
    },
    Role.SECRETARY: {
        Permission.PROFILE_READ,
        Permission.PROFILE_UPDATE,
        Permission.RESIDENT_CRUD,
        Permission.ANNOUNCEMENT_WRITE,
        Permission.ANNOUNCEMENT_READ,
        Permission.COMPLAINT_READ_ALL,
        Permission.COMPLAINT_RESOLVE,
        Permission.ORDER_READ_SOCIETY,
        Permission.ORDER_READ_DETAIL,
    },
    Role.RESIDENT: {
        Permission.PROFILE_READ,
        Permission.PROFILE_UPDATE,
        Permission.ANNOUNCEMENT_READ,
        Permission.COMPLAINT_CREATE,
        Permission.COMPLAINT_READ_ALL,
        Permission.COMPLAINT_UPDATE_OWN,
        Permission.COMPLAINT_DELETE_OWN,
        Permission.PRODUCT_READ,
        Permission.ORDER_CREATE,
        Permission.ORDER_READ_MINE,
        Permission.ORDER_READ_DETAIL,
    },
}


def require_permission(perm: Permission | str) -> Callable[..., Any]:
    """FastAPI dependency factory that checks if the current user's role has `perm`."""
    required = perm.value if isinstance(perm, Permission) else perm

    async def _permission_checker(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        role_str = current_user.get("role")
        try:
            role = Role(role_str)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid role",
            )

        allowed = {p.value for p in ROLE_PERMISSIONS.get(role, set())}
        if required not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {required}",
            )
        return current_user

    return _permission_checker
