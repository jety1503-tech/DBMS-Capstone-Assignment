import hashlib
import secrets
from datetime import timedelta, datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, field_validator, ConfigDict
from pymongo.errors import DuplicateKeyError
from ..config import DEV_RETURN_RESET_TOKEN
from ..db import users, revoked_tokens
from ..security import (get_current_user, hash_password, verify_password, create_token, make_user_doc, role_def)
from ..utils import clean, audit, now, diff

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _strong(p):
    if not (any(c.isalpha() for c in p) and any(c.isdigit() for c in p)):
        raise ValueError("Password must contain letters and digits")
    return p


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    phone: Optional[str] = Field(default=None, max_length=20)
    parentUserId: Optional[str] = None
    _v = field_validator("password")(_strong)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    phone: Optional[str] = Field(default=None, max_length=20)


class ResetRequestIn(BaseModel):
    email: EmailStr


class ResetConfirmIn(BaseModel):
    token: str
    newPassword: str = Field(min_length=8, max_length=72)
    _v = field_validator("newPassword")(_strong)


class ChangePasswordIn(BaseModel):
    currentPassword: str
    newPassword: str = Field(min_length=8, max_length=72)
    _v = field_validator("newPassword")(_strong)


def public(user):
    d = clean(user)
    d.pop("_jti", None)
    d.pop("_exp", None)
    rd = role_def(user["role"])
    d["roleLabel"], d["level"] = rd["label"], rd["level"]
    d["permissions"], d["approvalLimit"] = rd["permissions"], rd.get("approvalLimit")
    return d


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request):
    """Public sign-up always creates a Member (level 5) below a supervisor."""
    if body.parentUserId:
        parent = users.find_one({"_id": body.parentUserId, "role": "supervisor", "status": "active"})
        if not parent:
            raise HTTPException(400, "parentUserId must be an active supervisor")
    else:
        best = None
        for s in users.find({"role": "supervisor", "status": "active"}):
            c = users.count_documents({"parentUserId": s["_id"]})
            if best is None or c < best[0]:
                best = (c, s)
        if not best:
            raise HTTPException(400, "No supervisor available to assign this member to")
        parent = best[1]
    doc = make_user_doc(body.name, body.email, body.password, "member", parent, body.phone)
    try:
        users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "Email already registered")
    audit(doc["_id"], "USER_REGISTER", "user", doc["_id"], {"parent": parent["_id"]}, ip=request.client.host)
    return public(doc)


@router.post("/login")
def login(body: LoginIn, request: Request):
    user = users.find_one({"email": body.email.lower()})
    ip = request.client.host if request.client else None
    if not user or not verify_password(body.password, user["passwordHash"]):
        audit(user["_id"] if user else None, "LOGIN_FAILED", "user", user["_id"] if user else None,
              {"email": body.email.lower()}, ip=ip)
        raise HTTPException(401, "Invalid email or password")
    if user["status"] != "active":
        raise HTTPException(403, "Account is deactivated")
    users.update_one({"_id": user["_id"]}, {"$set": {"lastLoginAt": now()}})
    audit(user["_id"], "LOGIN", "user", user["_id"], ip=ip)
    return {"token": create_token(user), "user": public(user)}


@router.post("/logout")
def logout(request: Request, user=Depends(get_current_user)):
    revoked_tokens.insert_one({"_id": user["_jti"], "expiresAt": datetime.fromtimestamp(user["_exp"], timezone.utc)})
    audit(user["_id"], "LOGOUT", "user", user["_id"], ip=request.client.host)
    return {"message": "Logged out"}


@router.get("/me")
def me(user=Depends(get_current_user)):
    return public(user)


@router.put("/me")
def update_me(body: ProfileIn, request: Request, user=Depends(get_current_user)):
    protected = {"role", "parentUserId", "hierarchyPath", "status", "email", "passwordHash", "_id"}
    if body.model_extra and protected & set(body.model_extra):
        audit(user["_id"], "FORBIDDEN_PROFILE_CHANGE", "user", user["_id"],
              {"fields": sorted(protected & set(body.model_extra))}, ip=request.client.host)
        raise HTTPException(403, "You cannot change role, hierarchy, status or email yourself")
    changes = {k: v for k, v in {"name": body.name, "phone": body.phone}.items() if v is not None}
    if changes:
        users.update_one({"_id": user["_id"]}, {"$set": changes})
        audit(user["_id"], "PROFILE_UPDATE", "user", user["_id"], {"changes": diff(user, {**user, **changes}, list(changes))})
    return public(users.find_one({"_id": user["_id"]}))


@router.post("/change-password")
def change_password(body: ChangePasswordIn, user=Depends(get_current_user)):
    if not verify_password(body.currentPassword, user["passwordHash"]):
        raise HTTPException(400, "Current password is incorrect")
    users.update_one({"_id": user["_id"]}, {"$set": {"passwordHash": hash_password(body.newPassword)}})
    audit(user["_id"], "PASSWORD_CHANGE", "user", user["_id"])
    return {"message": "Password changed"}


@router.post("/password-reset/request")
def reset_request(body: ResetRequestIn):
    user = users.find_one({"email": body.email.lower()})
    out = {"message": "If the account exists, a reset token has been generated"}
    if user:
        token = secrets.token_urlsafe(24)
        users.update_one({"_id": user["_id"]}, {"$set": {
            "resetTokenHash": hashlib.sha256(token.encode()).hexdigest(),
            "resetTokenExpires": now() + timedelta(minutes=15)}})
        audit(user["_id"], "PASSWORD_RESET_REQUEST", "user", user["_id"])
        if DEV_RETURN_RESET_TOKEN:       # no email server in this project: token is returned for the demo
            out["devToken"] = token
    return out


@router.post("/password-reset/confirm")
def reset_confirm(body: ResetConfirmIn):
    h = hashlib.sha256(body.token.encode()).hexdigest()
    user = users.find_one({"resetTokenHash": h, "resetTokenExpires": {"$gt": now()}})
    if not user:
        raise HTTPException(400, "Invalid or expired reset token")
    users.update_one({"_id": user["_id"]}, {"$set": {"passwordHash": hash_password(body.newPassword)},
                                            "$unset": {"resetTokenHash": "", "resetTokenExpires": ""}})
    audit(user["_id"], "PASSWORD_RESET", "user", user["_id"])
    return {"message": "Password updated. You can log in now."}
