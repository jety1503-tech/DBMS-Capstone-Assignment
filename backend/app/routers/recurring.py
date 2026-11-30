from datetime import date as Date
from typing import Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from ..db import recurring
from ..security import get_current_user
from ..services import get_account, validate_category, process_recurring, money
from ..utils import clean, new_id, now, to_dt, audit

router = APIRouter(prefix="/api/recurring", tags=["Recurring"])


class RecurringIn(BaseModel):
    accountId: str
    type: Literal["income", "expense"]
    category: str
    amount: float = Field(gt=0, le=10_000_000)
    description: str = Field(min_length=2, max_length=100)
    frequency: Literal["weekly", "monthly", "yearly"]
    startDate: Date


@router.get("")
def list_recurring(user=Depends(get_current_user)):
    return clean(list(recurring.find({"userId": user["_id"]}).sort("nextRunDate", 1)))


@router.post("", status_code=201)
def create(body: RecurringIn, request: Request, user=Depends(get_current_user)):
    get_account(user["_id"], body.accountId)
    validate_category(body.category, body.type)
    doc = {"_id": new_id("REC"), "userId": user["_id"], **body.model_dump(exclude={"startDate"}),
           "amount": money(body.amount), "nextRunDate": to_dt(body.startDate), "active": True, "createdAt": now()}
    recurring.insert_one(doc)
    audit(user["_id"], "RECURRING_CREATE", "recurring", doc["_id"], ip=request.client.host)
    return clean(doc)


@router.post("/run")
def run(request: Request, user=Depends(get_current_user)):
    return clean(process_recurring(user, request.client.host))


@router.delete("/{rec_id}")
def stop(rec_id: str, user=Depends(get_current_user)):
    if recurring.update_one({"_id": rec_id, "userId": user["_id"]}, {"$set": {"active": False}}).matched_count != 1:
        raise HTTPException(404, "Recurring item not found")
    return {"message": "Recurring transaction stopped"}
