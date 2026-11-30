from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError
from ..db import categories
from ..security import get_current_user, require_permission
from ..utils import clean, audit

router = APIRouter(prefix="/api/categories", tags=["Categories"])


class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=40)
    type: Literal["income", "expense"]


@router.get("")
def list_categories(user=Depends(get_current_user)):
    return clean(list(categories.find().sort([("type", 1), ("name", 1)])))


@router.post("", status_code=201)
def add_category(body: CategoryIn, user=Depends(require_permission("category:manage"))):
    n = categories.count_documents({}) + 1
    doc = {"_id": f"CAT{n:03d}", **body.model_dump()}
    try:
        categories.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "Category already exists")
    audit(user["_id"], "CATEGORY_CREATE", "category", doc["_id"], {"name": body.name})
    return clean(doc)
