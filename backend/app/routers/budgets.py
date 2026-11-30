from datetime import date as Date, datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError
from ..db import budgets, goals, transactions, categories
from ..security import get_current_user, get_target
from ..services import money
from ..utils import clean, new_id, now, audit, to_dt

router = APIRouter(prefix="/api", tags=["Budgets & Savings"])


class BudgetIn(BaseModel):
    category: str = Field(min_length=2, max_length=40)
    monthlyLimit: float = Field(gt=0, le=10_000_000)
    month: int = Field(ge=1, le=12)
    year: int = Field(ge=2000, le=2100)


class BudgetUpdateIn(BaseModel):
    monthlyLimit: float = Field(gt=0, le=10_000_000)


class GoalIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    targetAmount: float = Field(gt=0, le=100_000_000)
    deadline: Optional[Date] = None


class GoalUpdateIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=60)
    targetAmount: Optional[float] = Field(default=None, gt=0, le=100_000_000)
    deadline: Optional[Date] = None


class ContributeIn(BaseModel):
    amount: float = Field(gt=0, le=10_000_000)


def month_range(month, year):
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone.utc)
    return start, end


def actual_spent(user_id, month, year):
    start, end = month_range(month, year)
    rows = transactions.aggregate([
        {"$match": {"userId": user_id, "type": "expense", "status": "completed", "date": {"$gte": start, "$lt": end}}},
        {"$group": {"_id": "$category", "spent": {"$sum": "$amount"}}}])
    return {r["_id"]: r["spent"] for r in rows}


def decorate(b):
    pct = b["spent"] / b["monthlyLimit"] * 100
    b["utilization"] = round(pct, 1)
    b["remaining"] = round(b["monthlyLimit"] - b["spent"], 2)
    b["state"] = "exceeded" if pct >= 100 else "warning" if pct >= 80 else "ok"
    return b


@router.get("/budgets")
def list_budgets(month: Optional[int] = None, year: Optional[int] = None, userId: Optional[str] = None,
                 user=Depends(get_current_user)):
    t = get_target(user, userId)
    today = Date.today()
    flt = {"userId": t["_id"], "month": month or today.month, "year": year or today.year}
    return clean([decorate(b) for b in budgets.find(flt).sort("category", 1)])


@router.get("/budgets/compare")
def compare(month: Optional[int] = None, year: Optional[int] = None, userId: Optional[str] = None,
            user=Depends(get_current_user)):
    """Planned (budget) vs actual (aggregated from transactions)."""
    t = get_target(user, userId)
    today = Date.today()
    m, y = month or today.month, year or today.year
    actual = actual_spent(t["_id"], m, y)
    planned = {b["category"]: b["monthlyLimit"] for b in budgets.find({"userId": t["_id"], "month": m, "year": y})}
    rows = []
    for cat in sorted(set(actual) | set(planned)):
        p, a = planned.get(cat, 0), actual.get(cat, 0)
        rows.append({"category": cat, "planned": p, "actual": round(a, 2), "difference": round(p - a, 2),
                     "overBudget": a > p if p else a > 0})
    return rows


@router.post("/budgets", status_code=201)
def create_budget(body: BudgetIn, request: Request, user=Depends(get_current_user)):
    if not categories.find_one({"name": body.category, "type": "expense"}):
        raise HTTPException(400, "Unknown expense category")
    spent = actual_spent(user["_id"], body.month, body.year).get(body.category, 0)
    doc = {"_id": new_id("BUD"), "userId": user["_id"], **body.model_dump(), "monthlyLimit": money(body.monthlyLimit),
           "spent": round(spent, 2), "createdAt": now()}
    try:
        budgets.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "A budget for this category and month already exists")
    audit(user["_id"], "BUDGET_CREATE", "budget", doc["_id"], {"category": body.category, "limit": body.monthlyLimit},
          ip=request.client.host)
    return clean(decorate(doc))


@router.put("/budgets/{budget_id}")
def update_budget(budget_id: str, body: BudgetUpdateIn, request: Request, user=Depends(get_current_user)):
    b = budgets.find_one_and_update({"_id": budget_id, "userId": user["_id"]},
                                    {"$set": {"monthlyLimit": money(body.monthlyLimit)}, "$unset": {"lastAlert": ""}},
                                    return_document=True)
    if not b:
        raise HTTPException(404, "Budget not found")
    audit(user["_id"], "BUDGET_UPDATE", "budget", budget_id, {"limit": body.monthlyLimit}, ip=request.client.host)
    return clean(decorate(b))


@router.delete("/budgets/{budget_id}")
def delete_budget(budget_id: str, request: Request, user=Depends(get_current_user)):
    if budgets.delete_one({"_id": budget_id, "userId": user["_id"]}).deleted_count != 1:
        raise HTTPException(404, "Budget not found")
    audit(user["_id"], "BUDGET_DELETE", "budget", budget_id, ip=request.client.host)
    return {"message": "Budget deleted"}


# ------------------------------------------------------------------ savings goals
def goal_view(g):
    g["progress"] = round(min(100, g["savedAmount"] / g["targetAmount"] * 100), 1)
    g["status"] = "completed" if g["savedAmount"] >= g["targetAmount"] else "active"
    return g


@router.get("/goals")
def list_goals(userId: Optional[str] = None, user=Depends(get_current_user)):
    t = get_target(user, userId)
    return clean([goal_view(g) for g in goals.find({"userId": t["_id"]}).sort("createdAt", -1)])


@router.post("/goals", status_code=201)
def create_goal(body: GoalIn, request: Request, user=Depends(get_current_user)):
    doc = {"_id": new_id("GOAL"), "userId": user["_id"], "name": body.name, "targetAmount": money(body.targetAmount),
           "savedAmount": 0.0, "deadline": to_dt(body.deadline) if body.deadline else None, "createdAt": now()}
    goals.insert_one(doc)
    audit(user["_id"], "GOAL_CREATE", "goal", doc["_id"], {"target": doc["targetAmount"]}, ip=request.client.host)
    return clean(goal_view(doc))


@router.put("/goals/{goal_id}")
def update_goal(goal_id: str, body: GoalUpdateIn, user=Depends(get_current_user)):
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
    if "deadline" in changes:
        changes["deadline"] = to_dt(changes["deadline"])
    g = goals.find_one_and_update({"_id": goal_id, "userId": user["_id"]}, {"$set": changes}, return_document=True)
    if not g:
        raise HTTPException(404, "Goal not found")
    return clean(goal_view(g))


@router.post("/goals/{goal_id}/contribute")
def contribute(goal_id: str, body: ContributeIn, request: Request, user=Depends(get_current_user)):
    g = goals.find_one_and_update({"_id": goal_id, "userId": user["_id"]}, {"$inc": {"savedAmount": money(body.amount)}},
                                  return_document=True)
    if not g:
        raise HTTPException(404, "Goal not found")
    audit(user["_id"], "GOAL_CONTRIBUTE", "goal", goal_id, {"amount": body.amount}, ip=request.client.host)
    return clean(goal_view(g))


@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: str, user=Depends(get_current_user)):
    if goals.delete_one({"_id": goal_id, "userId": user["_id"]}).deleted_count != 1:
        raise HTTPException(404, "Goal not found")
    return {"message": "Goal deleted"}
