import re
from typing import Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, EmailStr, Field, field_validator
from pymongo.errors import DuplicateKeyError
from ..constants import LEVEL, next_role, ROLE_ORDER
from ..db import users, roles
from ..security import (get_current_user, require_permission, make_user_doc, subtree_ids, get_target)
from ..utils import clean, audit, diff

router = APIRouter(prefix="/api", tags=["Users & Hierarchy"])
PROJECTION = {"passwordHash": 0, "resetTokenHash": 0, "resetTokenExpires": 0}


class UserCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    phone: Optional[str] = Field(default=None, max_length=20)
    role: Optional[str] = None

    @field_validator("password")
    @classmethod
    def strong(cls, p):
        if not (any(c.isalpha() for c in p) and any(c.isdigit() for c in p)):
            raise ValueError("Password must contain letters and digits")
        return p


class UserUpdateIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    phone: Optional[str] = Field(default=None, max_length=20)


class RoleIn(BaseModel):
    role: Literal["admin", "manager", "supervisor", "member"]


class StatusIn(BaseModel):
    status: Literal["active", "inactive"]


@router.get("/roles")
def list_roles(user=Depends(get_current_user)):
    return clean(list(roles.find().sort("level", 1)))


@router.post("/users", status_code=201)
def create_user(body: UserCreateIn, request: Request, actor=Depends(require_permission("user:create"))):
    """A user can only create accounts exactly one level below their own role."""
    allowed = next_role(actor["role"])
    if not allowed:
        raise HTTPException(403, "Your role cannot create users")
    if body.role and body.role != allowed:
        raise HTTPException(403, f"A {actor['role']} can only create '{allowed}' users")
    doc = make_user_doc(body.name, body.email, body.password, allowed, actor, body.phone)
    try:
        users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "Email already registered")
    audit(actor["_id"], "USER_CREATE", "user", doc["_id"], {"role": allowed, "email": doc["email"]}, ip=request.client.host)
    return clean(doc)


@router.get("/users")
def list_users(role: Optional[str] = None, status: Optional[str] = None, q: Optional[str] = None,
               page: int = Query(1, ge=1), limit: int = Query(50, ge=1, le=200),
               actor=Depends(require_permission("user:manage"))):
    flt = {"hierarchyPath": actor["_id"]}            # only people below me (uses the multikey index)
    if role:
        flt["role"] = role
    if status:
        flt["status"] = status
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        flt["$or"] = [{"name": rx}, {"email": rx}]
    total = users.count_documents(flt)
    items = list(users.find(flt, PROJECTION).sort([("hierarchyPath", 1), ("name", 1)]).skip((page - 1) * limit).limit(limit))
    return {"items": clean(items), "total": total, "page": page}


@router.get("/users/tree")
def user_tree(actor=Depends(require_permission("user:manage"))):
    nodes = list(users.find({"hierarchyPath": actor["_id"]}, PROJECTION).sort("name", 1))
    by_parent = {}
    for n in nodes:
        by_parent.setdefault(n["parentUserId"], []).append(n)

    def build(u):
        return {"_id": u["_id"], "name": u["name"], "role": u["role"], "status": u["status"],
                "children": [build(c) for c in by_parent.get(u["_id"], [])]}
    return build(actor)


@router.get("/users/{user_id}")
def get_user(user_id: str, actor=Depends(get_current_user)):
    t = get_target(actor, user_id)
    return clean(users.find_one({"_id": t["_id"]}, PROJECTION))


@router.put("/users/{user_id}")
def update_user(user_id: str, body: UserUpdateIn, request: Request, actor=Depends(require_permission("user:manage"))):
    t = get_target(actor, user_id)
    if t["_id"] == actor["_id"]:
        raise HTTPException(400, "Use /api/auth/me to edit your own profile")
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
    if changes:
        users.update_one({"_id": t["_id"]}, {"$set": changes})
        audit(actor["_id"], "USER_UPDATE", "user", t["_id"], {"changes": diff(t, {**t, **changes}, list(changes))},
              ip=request.client.host)
    return clean(users.find_one({"_id": t["_id"]}, PROJECTION))


@router.patch("/users/{user_id}/role")
def change_role(user_id: str, body: RoleIn, request: Request, actor=Depends(require_permission("user:manage"))):
    t = get_target(actor, user_id)
    if t["_id"] == actor["_id"]:
        raise HTTPException(403, "You cannot change your own role")
    new_level = LEVEL[body.role]
    if new_level <= LEVEL[actor["role"]]:
        raise HTTPException(403, "You can only assign roles below your own")
    parent = users.find_one({"_id": t["parentUserId"]})
    if parent and LEVEL[parent["role"]] >= new_level:
        raise HTTPException(400, f"New role must stay below the parent's role ({parent['role']})")
    for child in users.find({"parentUserId": t["_id"]}, {"role": 1}):
        if LEVEL[child["role"]] <= new_level:
            raise HTTPException(400, "New role must stay above this user's own subordinates")
    users.update_one({"_id": t["_id"]}, {"$set": {"role": body.role}})
    audit(actor["_id"], "ROLE_CHANGE", "user", t["_id"], {"from": t["role"], "to": body.role}, ip=request.client.host)
    return clean(users.find_one({"_id": t["_id"]}, PROJECTION))


@router.patch("/users/{user_id}/status")
def change_status(user_id: str, body: StatusIn, request: Request, actor=Depends(require_permission("user:manage"))):
    t = get_target(actor, user_id)
    if t["_id"] == actor["_id"]:
        raise HTTPException(403, "You cannot deactivate yourself")
    users.update_one({"_id": t["_id"]}, {"$set": {"status": body.status}})
    audit(actor["_id"], "USER_ACTIVATE" if body.status == "active" else "USER_DEACTIVATE", "user", t["_id"],
          ip=request.client.host)
    return clean(users.find_one({"_id": t["_id"]}, PROJECTION))
