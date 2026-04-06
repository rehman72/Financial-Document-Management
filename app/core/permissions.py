import json
from typing import List
from fastapi import Depends, HTTPException, status
from app.core.security import get_current_user
from app.models.user import User


def get_user_permissions(user: User) -> List[str]:
    """Aggregate all permissions from all roles assigned to the user."""
    permissions: set = set()
    for role in user.roles:
        raw = role.permissions
        role_perms = json.loads(raw) if isinstance(raw, str) else raw
        permissions.update(role_perms)
    return list(permissions)


def require_permission(permission: str):
    """
    Dependency factory that raises 403 if the current user lacks the given permission.
    Usage: current_user: User = Depends(require_permission("write"))
    """

    async def dependency(current_user: User = Depends(get_current_user)):
        user_perms = get_user_permissions(current_user)
        if permission not in user_perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission '{permission}' required",
            )
        return current_user

    return dependency
