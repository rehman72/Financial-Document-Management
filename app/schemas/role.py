import json
from pydantic import BaseModel, field_validator
from typing import List


class RoleCreate(BaseModel):
    name: str
    permissions: List[str]


class RoleResponse(BaseModel):
    id: int
    name: str
    permissions: List[str]

    @field_validator("permissions", mode="before")
    @classmethod
    def parse_permissions(cls, v):
        if isinstance(v, str):
            return json.loads(v)
        return v

    model_config = {"from_attributes": True}


class AssignRoleRequest(BaseModel):
    user_id: int
    role_name: str
