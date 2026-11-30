import csv
import io
import re
from datetime import date as Date, timedelta
from typing import Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from ..db import transactions
from ..security import get_current_user, get_target, resolve_scope
from ..services import record_transaction, update_transaction, reverse_transaction
from ..utils import clean, to_dt

router = APIRouter(prefix="/api/transactions", tags=["Transactions"])


class Payment(BaseModel):
    method: Literal["UPI", "Card", "Cash", "NetBanking", "Cheque", "Wallet"] = "UPI"
    reference: Optional[str] = Field(default="", max_length=60)


def _not_future(d):
    if d and d > Date.today() + timedelta(days=1):
        raise ValueError("Date cannot be in the future")
    return d


class TxnIn(BaseModel):
    accountId: str
    type: Literal["income", "expense"]
    category: str = Field(min_length=2, max_length=40)
    amount: float = Field(gt=0, le=10_000_000)
    description: str = Field(default="", max_length=200)
    date: Date
    payment: Payment = Payment()
    _v = field_validator("date")(_not_future)


class TxnUpdateIn(BaseModel):
    accountId: Optional[str] = None
    category: Optional[str] = Field(default=None, min_length=2, max_length=40)
    amount: Optional[float] = Field(default=None, gt=0, le=10_000_000)
    description: Optional[str] = Field(default=None, max_length=200)
    date: Optional[Date] = None
    payment: Optional[Payment] = None
    _v = field_validator("date")(_not_future)


def build_filter(user, scope, userId, type, category, accountId, status, dateFrom, dateTo, q, minAmount, maxAmount):
    if scope == "team":
        ids = resolve_scope(user, "team")
        flt = {"userId": {"$in": ids}}
    else:
        flt = {"userId": get_target(user, userId)["_id"]}
    if type:
        flt["type"] = type
    if category:
        flt["category"] = category
    if accountId:
        flt["accountId"] = accountId
    if status:
        flt["status"] = status
    if dateFrom or dateTo:
        flt["date"] = {}
        if dateFrom:
            flt["date"]["$gte"] = to_dt(dateFrom)
        if dateTo:
            flt["date"]["$lte"] = to_dt(dateTo)
    if q:
        flt["description"] = {"$regex": re.escape(q), "$options": "i"}
    if minAmount is not None or maxAmount is not None:     # comparison operators
        flt["amount"] = {}
        if minAmount is not None:
            flt["amount"]["$gte"] = minAmount
        if maxAmount is not None:
            flt["amount"]["$lte"] = maxAmount
    return flt


@router.get("")
def list_transactions(scope: Literal["me", "team"] = "me", userId: Optional[str] = None,
                      type: Optional[Literal["income", "expense", "transfer"]] = None,
                      category: Optional[str] = None, accountId: Optional[str] = None,
                      status: Optional[str] = None, dateFrom: Optional[Date] = None, dateTo: Optional[Date] = None,
                      q: Optional[str] = Query(None, max_length=60), minAmount: Optional[float] = None,
                      maxAmount: Optional[float] = None, sortBy: Literal["date", "amount"] = "date",
                      order: Literal["asc", "desc"] = "desc", page: int = Query(1, ge=1),
                      limit: int = Query(20, ge=1, le=100), user=Depends(get_current_user)):
    flt = build_filter(user, scope, userId, type, category, accountId, status, dateFrom, dateTo, q, minAmount, maxAmount)
    total = transactions.count_documents(flt)
    rows = list(transactions.find(flt).sort([(sortBy, 1 if order == "asc" else -1), ("_id", 1)])
                .skip((page - 1) * limit).limit(limit))
    if scope == "team":     # attach the owner's name for the team view
        from ..db import users
        names = {u["_id"]: u["name"] for u in users.find({"_id": {"$in": list({r["userId"] for r in rows})}}, {"name": 1})}
        for r in rows:
            r["userName"] = names.get(r["userId"])
    return {"items": clean(rows), "total": total, "page": page, "pages": max(1, -(-total // limit))}


@router.get("/export")
def export_csv(scope: Literal["me", "team"] = "me", userId: Optional[str] = None, type: Optional[str] = None,
               category: Optional[str] = None, accountId: Optional[str] = None, status: Optional[str] = None,
               dateFrom: Optional[Date] = None, dateTo: Optional[Date] = None, q: Optional[str] = None,
               minAmount: Optional[float] = None, maxAmount: Optional[float] = None, user=Depends(get_current_user)):
    flt = build_filter(user, scope, userId, type, category, accountId, status, dateFrom, dateTo, q, minAmount, maxAmount)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "date", "userId", "accountId", "type", "category", "amount", "description", "method", "status"])
    for t in transactions.find(flt).sort("date", -1).limit(10000):
        w.writerow([t["_id"], t["date"].date().isoformat(), t["userId"], t["accountId"], t["type"], t["category"],
                    t["amount"], t.get("description", ""), t.get("payment", {}).get("method", ""), t["status"]])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=transactions.csv"})


@router.post("", status_code=201)
def add_transaction(body: TxnIn, request: Request, user=Depends(get_current_user)):
    return clean(record_transaction(user, body.model_dump(), request.client.host))


@router.get("/{txn_id}")
def get_transaction(txn_id: str, user=Depends(get_current_user)):
    t = transactions.find_one({"_id": txn_id})
    if not t:
        raise HTTPException(404, "Transaction not found")
    get_target(user, t["userId"])        # must be mine or belong to someone below me
    return clean(t)


@router.put("/{txn_id}")
def edit_transaction(txn_id: str, body: TxnUpdateIn, request: Request, user=Depends(get_current_user)):
    return clean(update_transaction(user, txn_id, body.model_dump(exclude_none=True), request.client.host))


@router.delete("/{txn_id}")
def delete_transaction(txn_id: str, request: Request, user=Depends(get_current_user)):
    reverse_transaction(user, txn_id, request.client.host)
    return {"message": "Transaction reversed"}
