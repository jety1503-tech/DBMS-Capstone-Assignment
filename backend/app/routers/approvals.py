from datetime import date as Date, timedelta
from typing import Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from ..db import approvals
from ..security import get_current_user, require_permission, subtree_ids, resolve_scope
from ..services import submit_expense_request, approve_expense, reject_expense
from ..utils import clean
from .transactions import Payment

router = APIRouter(prefix="/api/approvals", tags=["Approvals"])


class RequestIn(BaseModel):
    accountId: str
    category: str = Field(min_length=2, max_length=40)
    amount: float = Field(gt=0, le=10_000_000)
    reason: str = Field(min_length=3, max_length=200)
    description: Optional[str] = Field(default="", max_length=200)
    date: Date
    payment: Payment = Payment()

    @field_validator("date")
    @classmethod
    def not_future(cls, d):
        if d > Date.today() + timedelta(days=1):
            raise ValueError("Date cannot be in the future")
        return d


class DecisionIn(BaseModel):
    note: Optional[str] = Field(default="", max_length=200)


LOOKUPS = [
    {"$lookup": {"from": "users", "localField": "submittedBy", "foreignField": "_id", "as": "sub"}},
    {"$lookup": {"from": "users", "localField": "assignedTo", "foreignField": "_id", "as": "asg"}},
    {"$addFields": {"submittedByName": {"$arrayElemAt": ["$sub.name", 0]},
                    "assignedToName": {"$arrayElemAt": ["$asg.name", 0]}}},
    {"$project": {"sub": 0, "asg": 0}},
]


@router.post("", status_code=201)
def submit(body: RequestIn, request: Request, user=Depends(require_permission("approval:submit"))):
    return clean(submit_expense_request(user, body.model_dump(), request.client.host))


@router.get("")
def list_requests(scope: Literal["mine", "assigned", "team"] = "mine", status: Optional[str] = None,
                  page: int = Query(1, ge=1), limit: int = Query(30, ge=1, le=100), user=Depends(get_current_user)):
    if scope == "mine":
        flt = {"submittedBy": user["_id"]}
    elif scope == "assigned":
        require_permission("approval:review")(user)
        flt = {"assignedTo": user["_id"]}
    else:
        require_permission("approval:monitor")(user)
        flt = {"submittedBy": {"$in": subtree_ids(user)}}
    if status:
        flt["status"] = status
    rows = list(approvals.aggregate([{"$match": flt}, {"$sort": {"createdAt": -1}},
                                     {"$skip": (page - 1) * limit}, {"$limit": limit}, *LOOKUPS]))
    return {"items": clean(rows), "total": approvals.count_documents(flt)}


@router.get("/activity")
def activity(scope: Literal["me", "team", "global"] = "team", user=Depends(get_current_user)):
    """Approval history across the hierarchy: $unwind the embedded history array, then $group."""
    ids = resolve_scope(user, scope)
    match = {} if ids is None else {"submittedBy": {"$in": ids}}
    rows = approvals.aggregate([{"$match": match}, {"$unwind": "$history"},
                                {"$group": {"_id": "$history.action", "count": {"$sum": 1}}},
                                {"$project": {"_id": 0, "action": "$_id", "count": 1}}, {"$sort": {"count": -1}}])
    return list(rows)


@router.get("/{request_id}")
def get_request(request_id: str, user=Depends(get_current_user)):
    rows = list(approvals.aggregate([{"$match": {"_id": request_id}}, *LOOKUPS]))
    if not rows:
        raise HTTPException(404, "Request not found")
    r = rows[0]
    allowed = user["_id"] in (r["submittedBy"], r["assignedTo"])
    if not allowed:
        from ..db import users
        sub = users.find_one({"_id": r["submittedBy"]}, {"hierarchyPath": 1})
        allowed = bool(sub) and user["_id"] in sub["hierarchyPath"]
    if not allowed:
        raise HTTPException(404, "Request not found")
    return clean(r)


@router.post("/{request_id}/approve")
def approve(request_id: str, body: DecisionIn, request: Request, user=Depends(require_permission("approval:review"))):
    return approve_expense(user, request_id, body.note or "", request.client.host)


@router.post("/{request_id}/reject")
def reject(request_id: str, body: DecisionIn, request: Request, user=Depends(require_permission("approval:review"))):
    return reject_expense(user, request_id, body.note or "", request.client.host)
