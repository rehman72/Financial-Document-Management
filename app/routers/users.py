import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.role import RoleResponse
from app.core.security import get_current_user
from app.core.permissions import get_user_permissions

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/{user_id}/roles", response_model=List[RoleResponse])
async def get_user_roles(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get all roles assigned to a user."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return [
        RoleResponse(
            id=r.id,
            name=r.name,
            permissions=json.loads(r.permissions) if isinstance(r.permissions, str) else r.permissions,
        )
        for r in user.roles
    ]


@router.get("/{user_id}/permissions")
async def get_user_permissions_endpoint(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """View all effective permissions for a user (union of all role permissions)."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    permissions = get_user_permissions(user)
    return {
        "user_id": user.id,
        "username": user.username,
        "permissions": sorted(permissions),
    }
