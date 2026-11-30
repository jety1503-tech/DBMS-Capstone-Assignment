"""Module 8: indexes and explain('executionStats') comparisons (collection scan vs index)."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from ..db import db, transactions, approvals, users
from ..security import require_permission
from ..utils import clean

router = APIRouter(prefix="/api/optimization", tags=["Database Optimization"])


def _find(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = _find(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find(v, key)
            if r is not None:
                return r
    return None


def _stages(obj, acc):
    if isinstance(obj, dict):
        if isinstance(obj.get("stage"), str):
            acc.append(obj["stage"])
        for v in obj.values():
            _stages(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _stages(v, acc)
    return acc


def _stats(explain):
    es = _find(explain, "executionStats") or {}
    plan = (explain.get("queryPlanner") or _find(explain, "queryPlanner") or {}).get("winningPlan", {})
    stages = _stages(plan, [])
    return {"stages": " > ".join(dict.fromkeys(stages)) or "n/a", "nReturned": es.get("nReturned"),
            "keysExamined": es.get("totalKeysExamined"), "docsExamined": es.get("totalDocsExamined"),
            "timeMs": es.get("executionTimeMillis")}


def _explain_find(coll, flt, sort, hint):
    cmd = {"find": coll.name, "filter": flt, "hint": hint}
    if sort:
        cmd["sort"] = sort
    return _stats(db.command({"explain": cmd, "verbosity": "executionStats"}))


def _explain_agg(coll, pipeline, hint):
    cmd = {"aggregate": coll.name, "pipeline": pipeline, "cursor": {}, "hint": hint}
    return _stats(db.command({"explain": cmd, "verbosity": "executionStats"}))


def run_comparison():
    top = list(transactions.aggregate([{"$group": {"_id": "$userId", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}, {"$limit": 1}]))
    uid = top[0]["_id"] if top else "none"
    lo, hi = datetime(2026, 1, 1, tzinfo=timezone.utc), datetime(2026, 12, 31, tzinfo=timezone.utc)
    sup = approvals.find_one({"status": "pending"}) or {}
    tests = [
        ("Transactions of one user in a date range, newest first",
         lambda h: _explain_find(transactions, {"userId": uid, "date": {"$gte": lo, "$lte": hi}}, {"date": -1}, h),
         {"$natural": 1}, {"userId": 1, "date": -1}),
        ("Pending approvals assigned to one approver",
         lambda h: _explain_find(approvals, {"assignedTo": sup.get("assignedTo", "x"), "status": "pending"}, None, h),
         {"$natural": 1}, {"assignedTo": 1, "status": 1}),
        ("Aggregation: category totals of one user",
         lambda h: _explain_agg(transactions, [{"$match": {"userId": uid, "type": "expense", "status": "completed"}},
                                               {"$group": {"_id": "$category", "total": {"$sum": "$amount"}}}], h),
         {"$natural": 1}, {"userId": 1, "type": 1, "status": 1, "category": 1}),
    ]
    out = []
    for title, fn, h_before, h_after in tests:
        row = {"query": title}
        try:
            row["withoutIndex"], row["withIndex"] = fn(h_before), fn(h_after)
        except Exception as e:
            row["error"] = str(e)[:200]
        out.append(row)
    return {"documentsInTransactions": transactions.estimated_document_count(), "results": out}


@router.get("/indexes")
def indexes(user=Depends(require_permission("db:optimize"))):
    out = {}
    for name in sorted(db.list_collection_names()):
        out[name] = [{"name": i["name"], "key": dict(i["key"]), "unique": bool(i.get("unique")),
                      "ttl": i.get("expireAfterSeconds")} for i in db[name].list_indexes()]
    return out


@router.get("/collections")
def collection_stats(user=Depends(require_permission("db:optimize"))):
    rows = [{"collection": n, "documents": db[n].estimated_document_count()} for n in sorted(db.list_collection_names())]
    return {"collections": rows, "total": sum(r["documents"] for r in rows)}


@router.post("/compare")
def compare(user=Depends(require_permission("db:optimize"))):
    return clean(run_comparison())
