"""Authentication (bcrypt + JWT), role based authorization and hierarchy helpers."""
import uuid
from datetime import timedelta
import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from .config import JWT_SECRET, JWT_ALG, JWT_EXPIRE_MINUTES
from .constants import ROLE_DEFS
from .db import users, roles, revoked_tokens
from .utils import now, new_id

bearer = HTTPBearer(auto_error=False)
_roles = {}


def load_roles():
    global _roles
    _roles = {r["_id"]: r for r in roles.find()}


def role_def(role):
    if not _roles:
        load_roles()
    return _roles.get(role) or {"_id": role, **ROLE_DEFS[role]}


def hash_password(p):
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()


def verify_password(p, h):
    try:
        return bcrypt.checkpw(p.encode(), h.encode())
    except Exception:
        return False


def create_token(user):
    exp = now() + timedelta(minutes=JWT_EXPIRE_MINUTES)
    return jwt.encode({"sub": user["_id"], "role": user["role"], "jti": uuid.uuid4().hex,
                       "iat": now(), "exp": exp}, JWT_SECRET, algorithm=JWT_ALG)


def make_user_doc(name, email, password, role, parent, phone=None, password_hash=None):
    path = (parent["hierarchyPath"] + [parent["_id"]]) if parent else []
    return {"_id": new_id("USER"), "name": name.strip(), "email": email.lower(),
            "passwordHash": password_hash or hash_password(password), "phone": phone, "role": role,
            "parentUserId": parent["_id"] if parent else None, "hierarchyPath": path,
            "status": "active", "createdAt": now(), "lastLoginAt": None}


def get_current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    if creds is None:
        raise HTTPException(401, "Not authenticated")
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token")
    if revoked_tokens.find_one({"_id": payload["jti"]}):
        raise HTTPException(401, "Token has been revoked (logged out)")
    user = users.find_one({"_id": payload["sub"]})
    if not user or user["status"] != "active":
        raise HTTPException(401, "Account is inactive or does not exist")
    user["_jti"], user["_exp"] = payload["jti"], payload["exp"]
    return user


def has_perm(user, perm):
    return perm in role_def(user["role"]).get("permissions", [])


def require_permission(perm):
    def dep(user=Depends(get_current_user)):
        if not has_perm(user, perm):
            raise HTTPException(403, f"Permission '{perm}' required")
        return user
    return dep


# ---------- hierarchy helpers (enforced in the backend, never only in the UI) ----------
def subtree_ids(actor):
    """All descendants of actor, found through the hierarchyPath array (multikey index)."""
    return [u["_id"] for u in users.find({"hierarchyPath": actor["_id"]}, {"_id": 1})]


def get_target(actor, user_id):
    """Self, or a user somewhere below the actor. Everything else is reported as not found."""
    if not user_id or user_id == actor["_id"]:
        return actor
    t = users.find_one({"_id": user_id})
    if not t or actor["_id"] not in t.get("hierarchyPath", []):
        raise HTTPException(404, "User not found")
    return t


def resolve_scope(actor, scope):
    """Returns a list of user ids, or None meaning 'everyone' (platform wide)."""
    if scope == "me":
        return [actor["_id"]]
    if scope == "team":
        if not has_perm(actor, "analytics:team"):
            raise HTTPException(403, "Team analytics not allowed for your role")
        return subtree_ids(actor)
    if scope == "global":
        if not has_perm(actor, "analytics:global"):
            raise HTTPException(403, "Global analytics not allowed for your role")
        return None
    raise HTTPException(400, "scope must be me, team or global")
