from enum import Enum
from typing import Callable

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

    ANNOUNCEMENT_WRITE = "announcement:write"
    ANNOUNCEMENT_READ = "announcement:read"

    COMPLAINT_CREATE = "complaint:create"
    COMPLAINT_READ_ALL = "complaint:read_all"
    COMPLAINT_UPDATE_OWN = "complaint:update_own"
    COMPLAINT_DELETE_OWN = "complaint:delete_own"
    COMPLAINT_RESOLVE = "complaint:resolve"


ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.ADMIN: {
        Permission.SOCIETY_CREATE,
        Permission.USERS_BULK_UPLOAD,
        Permission.PROFILE_READ,
    },
    Role.SECRETARY: {
        Permission.PROFILE_READ,
        Permission.RESIDENT_CRUD,
        Permission.ANNOUNCEMENT_WRITE,
        Permission.ANNOUNCEMENT_READ,
        Permission.COMPLAINT_READ_ALL,
        Permission.COMPLAINT_RESOLVE,
    },
    Role.RESIDENT: {
        Permission.PROFILE_READ,
        Permission.ANNOUNCEMENT_READ,
        Permission.COMPLAINT_CREATE,
        Permission.COMPLAINT_READ_ALL,
        Permission.COMPLAINT_UPDATE_OWN,
        Permission.COMPLAINT_DELETE_OWN,
    },
}


def require_permission(perm: Permission | str) -> Callable:
    """FastAPI dependency factory that checks if the current user's role has `perm`."""
    required = perm.value if isinstance(perm, Permission) else perm

    async def _permission_checker(current_user: dict = Depends(get_current_user)) -> dict:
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
