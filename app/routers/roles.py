import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User, Role
from app.schemas.role import RoleCreate, RoleResponse, AssignRoleRequest
from app.core.permissions import require_permission

router = APIRouter(tags=["Roles & Permissions"])


@router.post("/roles/create", response_model=RoleResponse, status_code=status.HTTP_201_CREATED)
async def create_role(
    role_data: RoleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("manage_roles")),
):
    """Create a new role with a list of permissions. Requires 'manage_roles'."""
    if db.query(Role).filter(Role.name == role_data.name).first():
        raise HTTPException(status_code=400, detail="Role already exists")

    role = Role(name=role_data.name, permissions=json.dumps(role_data.permissions))
    db.add(role)
    db.commit()
    db.refresh(role)

    return RoleResponse(
        id=role.id,
        name=role.name,
        permissions=json.loads(role.permissions),
    )


@router.post("/users/assign-role", status_code=status.HTTP_200_OK)
async def assign_role(
    request: AssignRoleRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("manage_roles")),
):
    """Assign an existing role to a user. Requires 'manage_roles'."""
    user = db.query(User).filter(User.id == request.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    role = db.query(Role).filter(Role.name == request.role_name).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")

    if role not in user.roles:
        user.roles.append(role)
        db.commit()

    return {"message": f"Role '{request.role_name}' assigned to user '{user.username}'"}
