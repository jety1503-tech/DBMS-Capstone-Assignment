"""Notifications and audit logs (login history, modification history, approval history)."""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from ..db import notifications, audit_logs, users
from ..security import get_current_user, has_perm, subtree_ids
from ..utils import clean

router = APIRouter(prefix="/api", tags=["Notifications & Audit"])


@router.get("/notifications")
def list_notifications(unread: bool = False, limit: int = Query(30, ge=1, le=100), user=Depends(get_current_user)):
    flt = {"userId": user["_id"]}
    if unread:
        flt["read"] = False
    return {"items": clean(list(notifications.find(flt).sort("createdAt", -1).limit(limit))),
            "unreadCount": notifications.count_documents({"userId": user["_id"], "read": False})}


@router.patch("/notifications/{nid}/read")
def mark_read(nid: str, user=Depends(get_current_user)):
    if notifications.update_one({"_id": nid, "userId": user["_id"]}, {"$set": {"read": True}}).matched_count != 1:
        raise HTTPException(404, "Notification not found")
    return {"message": "ok"}


@router.post("/notifications/read-all")
def read_all(user=Depends(get_current_user)):
    r = notifications.update_many({"userId": user["_id"], "read": False}, {"$set": {"read": True}})
    return {"updated": r.modified_count}


@router.get("/audit")
def audit_list(action: Optional[str] = None, actorId: Optional[str] = None, page: int = Query(1, ge=1),
               limit: int = Query(30, ge=1, le=100), user=Depends(get_current_user)):
    """Members see only their own history; managers and above also see people below them;
    the super admin sees the whole platform."""
    if has_perm(user, "audit:global"):
        flt = {}
    elif has_perm(user, "audit:team"):
        flt = {"actorId": {"$in": subtree_ids(user) + [user["_id"]]}}
    else:
        flt = {"actorId": user["_id"]}
    if action:
        flt["action"] = action
    if actorId:
        flt = {"$and": [flt, {"actorId": actorId}]}
    rows = list(audit_logs.find(flt).sort("createdAt", -1).skip((page - 1) * limit).limit(limit))
    names = {u["_id"]: u["name"] for u in users.find({"_id": {"$in": list({r["actorId"] for r in rows if r.get("actorId")})}}, {"name": 1})}
    for r in rows:
        r["actorName"] = names.get(r.get("actorId"))
    return {"items": clean(rows), "total": audit_logs.count_documents(flt),
            "actions": sorted(audit_logs.distinct("action", flt if "$and" not in flt else {}))}
