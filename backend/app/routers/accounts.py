from typing import Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from ..db import accounts, transactions
from ..security import get_current_user, get_target
from ..services import transfer_funds, money
from ..utils import clean, new_id, now, audit, diff

router = APIRouter(prefix="/api/accounts", tags=["Accounts"])
AType = Literal["bank", "wallet", "cash", "investment"]


class AccountIn(BaseModel):
    accountName: str = Field(min_length=2, max_length=60)
    accountType: AType
    balance: float = Field(default=0, ge=0, le=100_000_000)
    currency: str = Field(default="INR", min_length=3, max_length=3)


class AccountUpdateIn(BaseModel):
    accountName: Optional[str] = Field(default=None, min_length=2, max_length=60)
    accountType: Optional[AType] = None


class TransferIn(BaseModel):
    fromAccountId: str
    toAccountId: str
    amount: float = Field(gt=0, le=10_000_000)
    note: Optional[str] = Field(default="", max_length=120)


@router.get("")
def list_accounts(userId: Optional[str] = None, user=Depends(get_current_user)):
    t = get_target(user, userId)          # a manager can view (read-only) accounts of people below
    return clean(list(accounts.find({"userId": t["_id"]}).sort("createdAt", 1)))


@router.get("/summary")
def summary(userId: Optional[str] = None, user=Depends(get_current_user)):
    t = get_target(user, userId)
    rows = list(accounts.aggregate([
        {"$match": {"userId": t["_id"], "status": "active"}},
        {"$group": {"_id": "$accountType", "total": {"$sum": "$balance"}, "count": {"$sum": 1}}},
        {"$sort": {"total": -1}}]))
    return {"totalAssets": round(sum(r["total"] for r in rows), 2),
            "byType": [{"type": r["_id"], "total": round(r["total"], 2), "count": r["count"]} for r in rows]}


@router.post("", status_code=201)
def create_account(body: AccountIn, request: Request, user=Depends(get_current_user)):
    ts = now()
    doc = {"_id": new_id("ACC"), "userId": user["_id"], **body.model_dump(), "balance": money(body.balance),
           "status": "active", "createdAt": ts, "updatedAt": ts}
    accounts.insert_one(doc)
    audit(user["_id"], "ACCOUNT_CREATE", "account", doc["_id"], {"type": doc["accountType"]}, ip=request.client.host)
    return clean(doc)


@router.post("/transfer")
def transfer(body: TransferIn, request: Request, user=Depends(get_current_user)):
    return transfer_funds(user, body.fromAccountId, body.toAccountId, body.amount, body.note or "", request.client.host)


@router.get("/{account_id}/history")
def history(account_id: str, userId: Optional[str] = None, user=Depends(get_current_user)):
    t = get_target(user, userId)
    if not accounts.find_one({"_id": account_id, "userId": t["_id"]}):
        raise HTTPException(404, "Account not found")
    rows = transactions.find({"accountId": account_id}).sort("date", -1).limit(100)
    return clean(list(rows))


@router.put("/{account_id}")
def update_account(account_id: str, body: AccountUpdateIn, request: Request, user=Depends(get_current_user)):
    acc = accounts.find_one({"_id": account_id, "userId": user["_id"]})
    if not acc:
        raise HTTPException(404, "Account not found")
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
    if changes:
        accounts.update_one({"_id": account_id}, {"$set": {**changes, "updatedAt": now()}})
        audit(user["_id"], "ACCOUNT_UPDATE", "account", account_id, {"changes": diff(acc, {**acc, **changes}, list(changes))},
              ip=request.client.host)
    return clean(accounts.find_one({"_id": account_id}))


@router.delete("/{account_id}")
def deactivate(account_id: str, request: Request, user=Depends(get_current_user)):
    acc = accounts.find_one({"_id": account_id, "userId": user["_id"]})
    if not acc:
        raise HTTPException(404, "Account not found")
    if acc["balance"] > 0:
        raise HTTPException(400, "Transfer the remaining balance to another account before deactivating")
    accounts.update_one({"_id": account_id}, {"$set": {"status": "inactive", "updatedAt": now()}})
    audit(user["_id"], "ACCOUNT_DEACTIVATE", "account", account_id, ip=request.client.host)
    return {"message": "Account deactivated"}


@router.patch("/{account_id}/activate")
def activate(account_id: str, request: Request, user=Depends(get_current_user)):
    res = accounts.update_one({"_id": account_id, "userId": user["_id"]}, {"$set": {"status": "active", "updatedAt": now()}})
    if res.matched_count != 1:
        raise HTTPException(404, "Account not found")
    audit(user["_id"], "ACCOUNT_ACTIVATE", "account", account_id, ip=request.client.host)
    return {"message": "Account activated"}
