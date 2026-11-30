from typing import Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from ..db import reports
from ..security import get_current_user, resolve_scope
from ..utils import clean, new_id, now, audit
from .analytics import summary_data, categories_data, monthly_data, ranking_data

router = APIRouter(prefix="/api/reports", tags=["Reports"])


class ReportIn(BaseModel):
    title: Optional[str] = Field(default=None, max_length=80)
    scope: Literal["me", "team", "global"] = "me"


@router.post("/generate", status_code=201)
def generate(body: ReportIn, request: Request, user=Depends(get_current_user)):
    ids = resolve_scope(user, body.scope)
    doc = {"_id": new_id("RPT"), "generatedBy": user["_id"], "scope": body.scope,
           "title": body.title or f"{body.scope.title()} financial report", "createdAt": now(),
           "summary": summary_data(ids), "topCategories": categories_data(ids, limit=5),
           "monthly": monthly_data(ids, 6), "topSpenders": ranking_data(ids, 5) if body.scope != "me" else []}
    reports.insert_one(doc)
    audit(user["_id"], "REPORT_GENERATE", "report", doc["_id"], {"scope": body.scope}, ip=request.client.host)
    return clean(doc)


@router.get("")
def list_reports(user=Depends(get_current_user)):
    return clean(list(reports.find({"generatedBy": user["_id"]}, {"title": 1, "scope": 1, "createdAt": 1})
                      .sort("createdAt", -1).limit(30)))


@router.get("/{report_id}")
def get_report(report_id: str, user=Depends(get_current_user)):
    r = reports.find_one({"_id": report_id, "generatedBy": user["_id"]})
    if not r:
        raise HTTPException(404, "Report not found")
    return clean(r)
