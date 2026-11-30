"""Financial analytics: every report below is a MongoDB aggregation pipeline."""
from datetime import date as Date, datetime, timezone
from typing import Optional, Literal
from fastapi import APIRouter, Depends, Query
from ..db import transactions, accounts, approvals, budgets, users
from ..security import get_current_user, resolve_scope, require_permission
from ..utils import clean, to_dt

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])
Scope = Literal["me", "team", "global"]


def _m(ids, extra=None):
    m = {} if ids is None else {"userId": {"$in": ids}}
    m.update(extra or {})
    return m


def _dates(date_from, date_to):
    if not (date_from or date_to):
        return {}
    d = {}
    if date_from:
        d["$gte"] = to_dt(date_from)
    if date_to:
        d["$lte"] = to_dt(date_to)
    return {"date": d}


def categories_data(ids, date_from=None, date_to=None, limit=None):
    pipeline = [{"$match": _m(ids, {"type": "expense", "status": "completed", **_dates(date_from, date_to)})},
                {"$group": {"_id": "$category", "totalSpent": {"$sum": "$amount"},
                            "transactionCount": {"$sum": 1}, "average": {"$avg": "$amount"}}},
                {"$sort": {"totalSpent": -1}}]
    if limit:
        pipeline.append({"$limit": limit})
    pipeline.append({"$project": {"_id": 0, "category": "$_id", "totalSpent": 1, "transactionCount": 1, "average": 1}})
    rows = list(transactions.aggregate(pipeline))
    total = sum(r["totalSpent"] for r in rows) or 1
    for r in rows:
        r["percent"] = round(r["totalSpent"] / total * 100, 1)
    return rows


def summary_data(ids, date_from=None, date_to=None):
    rows = {r["_id"]: r for r in transactions.aggregate([
        {"$match": _m(ids, {"status": "completed", "type": {"$in": ["income", "expense"]}, **_dates(date_from, date_to)})},
        {"$group": {"_id": "$type", "total": {"$sum": "$amount"}, "count": {"$sum": 1}}}])}
    income, expense = rows.get("income", {}).get("total", 0), rows.get("expense", {}).get("total", 0)
    acc_match = {"status": "active"} if ids is None else {"status": "active", "userId": {"$in": ids}}
    assets = list(accounts.aggregate([{"$match": acc_match}, {"$group": {"_id": None, "t": {"$sum": "$balance"}}}]))
    ap_match = {"status": "pending"} if ids is None else {"status": "pending", "submittedBy": {"$in": ids}}
    top = categories_data(ids, date_from, date_to, 1)
    return {"totalIncome": income, "totalExpense": expense, "netSavings": income - expense,
            "transactionCount": sum(r["count"] for r in rows.values()),
            "totalAssets": assets[0]["t"] if assets else 0,
            "pendingApprovals": approvals.count_documents(ap_match),
            "highestCategory": top[0] if top else None,
            "users": len(ids) if ids is not None else users.count_documents({})}


def monthly_data(ids, months=12):
    today = datetime.now(timezone.utc)
    idx = today.year * 12 + today.month - 1 - (months - 1)
    start = datetime(idx // 12, idx % 12 + 1, 1, tzinfo=timezone.utc)
    pipeline = [
        {"$match": _m(ids, {"status": "completed", "type": {"$in": ["income", "expense"]}, "date": {"$gte": start}})},
        {"$group": {"_id": {"$dateToString": {"format": "%Y-%m", "date": "$date"}},
                    "income": {"$sum": {"$cond": [{"$eq": ["$type", "income"]}, "$amount", 0]}},
                    "expense": {"$sum": {"$cond": [{"$eq": ["$type", "expense"]}, "$amount", 0]}}}},
        {"$project": {"_id": 0, "month": "$_id", "income": 1, "expense": 1,
                      "savings": {"$subtract": ["$income", "$expense"]}}},
        {"$sort": {"month": 1}}]
    return list(transactions.aggregate(pipeline))


def ranking_data(ids, limit=10):
    return list(transactions.aggregate([
        {"$match": _m(ids, {"type": "expense", "status": "completed"})},
        {"$group": {"_id": "$userId", "totalSpent": {"$sum": "$amount"}, "transactions": {"$sum": 1}}},
        {"$sort": {"totalSpent": -1}}, {"$limit": limit},
        {"$lookup": {"from": "users", "localField": "_id", "foreignField": "_id", "as": "u"}},
        {"$unwind": "$u"},
        {"$project": {"_id": 0, "userId": "$_id", "name": "$u.name", "role": "$u.role",
                      "totalSpent": 1, "transactions": 1}}]))


@router.get("/summary")
def summary(scope: Scope = "me", dateFrom: Optional[Date] = None, dateTo: Optional[Date] = None,
            user=Depends(get_current_user)):
    return clean(summary_data(resolve_scope(user, scope), dateFrom, dateTo))


@router.get("/monthly")
def monthly(scope: Scope = "me", months: int = Query(12, ge=1, le=24), user=Depends(get_current_user)):
    return clean(monthly_data(resolve_scope(user, scope), months))


@router.get("/categories")
def categories(scope: Scope = "me", limit: Optional[int] = Query(None, ge=1, le=20), dateFrom: Optional[Date] = None,
               dateTo: Optional[Date] = None, user=Depends(get_current_user)):
    return clean(categories_data(resolve_scope(user, scope), dateFrom, dateTo, limit))


@router.get("/comparison")
def comparison(scope: Scope = "me", month: Optional[int] = None, year: Optional[int] = None,
               user=Depends(get_current_user)):
    ids = resolve_scope(user, scope)
    today = Date.today()
    m, y = month or today.month, year or today.year
    pm, py = (m - 1, y) if m > 1 else (12, y - 1)
    cur, prev = f"{y}-{m:02d}", f"{py}-{pm:02d}"
    start = datetime(py, pm, 1, tzinfo=timezone.utc)
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=timezone.utc)
    rows = {r["_id"]: r for r in transactions.aggregate([
        {"$match": _m(ids, {"status": "completed", "type": "expense", "date": {"$gte": start, "$lt": end}})},
        {"$group": {"_id": {"$dateToString": {"format": "%Y-%m", "date": "$date"}}, "total": {"$sum": "$amount"},
                    "count": {"$sum": 1}}}])}
    c, p = rows.get(cur, {}).get("total", 0), rows.get(prev, {}).get("total", 0)
    return clean({"current": {"month": cur, "total": c}, "previous": {"month": prev, "total": p},
                  "changePercent": round((c - p) / p * 100, 1) if p else None})


@router.get("/users")
def user_ranking(scope: Scope = "team", limit: int = Query(10, ge=1, le=50), user=Depends(get_current_user)):
    return clean(ranking_data(resolve_scope(user, scope), limit))


@router.get("/teams")
def team_report(user=Depends(require_permission("analytics:team"))):
    """Spending per direct team below the viewer. The team head is the element right after the viewer
    in each user's path (hierarchyPath + own id)."""
    ids = resolve_scope(user, "team")
    pipeline = [
        {"$match": {"userId": {"$in": ids}, "status": "completed", "type": {"$in": ["income", "expense"]}}},
        {"$lookup": {"from": "users", "localField": "userId", "foreignField": "_id", "as": "u"}},
        {"$unwind": "$u"},
        {"$addFields": {"chain": {"$concatArrays": ["$u.hierarchyPath", ["$u._id"]]}}},
        {"$addFields": {"head": {"$arrayElemAt": ["$chain", {"$add": [{"$indexOfArray": ["$chain", user["_id"]]}, 1]}]}}},
        {"$group": {"_id": "$head",
                    "expense": {"$sum": {"$cond": [{"$eq": ["$type", "expense"]}, "$amount", 0]}},
                    "income": {"$sum": {"$cond": [{"$eq": ["$type", "income"]}, "$amount", 0]}},
                    "transactions": {"$sum": 1}, "members": {"$addToSet": "$userId"}}},
        {"$lookup": {"from": "users", "localField": "_id", "foreignField": "_id", "as": "h"}},
        {"$unwind": "$h"},
        {"$project": {"_id": 0, "teamHeadId": "$_id", "name": "$h.name", "role": "$h.role", "expense": 1, "income": 1,
                      "transactions": 1, "activeUsers": {"$size": "$members"}}},
        {"$sort": {"expense": -1}}]
    return clean(list(transactions.aggregate(pipeline)))


@router.get("/budget-utilization")
def budget_utilization(scope: Scope = "me", month: Optional[int] = None, year: Optional[int] = None,
                       limit: int = Query(10, ge=1, le=50), user=Depends(get_current_user)):
    ids = resolve_scope(user, scope)
    today = Date.today()
    match = _m(ids, {"month": month or today.month, "year": year or today.year})
    rows = budgets.aggregate([
        {"$match": match},
        {"$project": {"userId": 1, "category": 1, "monthlyLimit": 1, "spent": 1,
                      "utilization": {"$multiply": [{"$divide": ["$spent", "$monthlyLimit"]}, 100]}}},
        {"$sort": {"utilization": -1}}, {"$limit": limit},
        {"$lookup": {"from": "users", "localField": "userId", "foreignField": "_id", "as": "u"}},
        {"$addFields": {"userName": {"$arrayElemAt": ["$u.name", 0]}}}, {"$project": {"u": 0}}])
    return clean(list(rows))


@router.get("/approval-stats")
def approval_stats(scope: Scope = "me", user=Depends(get_current_user)):
    ids = resolve_scope(user, scope)
    match = {} if ids is None else {"submittedBy": {"$in": ids}}
    rows = approvals.aggregate([{"$match": match}, {"$group": {"_id": "$status", "count": {"$sum": 1},
                                                                 "amount": {"$sum": "$amount"}}},
                                {"$project": {"_id": 0, "status": "$_id", "count": 1, "amount": 1}}])
    return clean(list(rows))


@router.get("/role-distribution")
def role_distribution(user=Depends(require_permission("analytics:team"))):
    from ..security import subtree_ids
    rows = users.aggregate([{"$match": {"_id": {"$in": subtree_ids(user)}}},
                            {"$group": {"_id": "$role", "count": {"$sum": 1},
                                        "active": {"$sum": {"$cond": [{"$eq": ["$status", "active"]}, 1, 0]}}}},
                            {"$project": {"_id": 0, "role": "$_id", "count": 1, "active": 1}}])
    return list(rows)


@router.get("/top-expenses")
def top_expenses(scope: Scope = "me", limit: int = Query(5, ge=1, le=20), minAmount: float = 0,
                 user=Depends(get_current_user)):
    ids = resolve_scope(user, scope)
    flt = _m(ids, {"type": "expense", "status": "completed", "amount": {"$gte": minAmount}})
    proj = {"description": 1, "amount": 1, "category": 1, "date": 1, "userId": 1}      # projection
    return clean(list(transactions.find(flt, proj).sort("amount", -1).limit(limit)))
