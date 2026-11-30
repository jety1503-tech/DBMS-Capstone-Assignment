import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import DuplicateKeyError, WriteError, ServerSelectionTimeoutError, OperationFailure
from .config import CORS_ORIGINS
from .db import init_db
from .security import load_roles
from .triggers import start_trigger
from .routers import auth, users, accounts, transactions, budgets, approvals, analytics, reports, activity, \
    optimization, recurring, categories

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app):
    init_db()
    load_roles()
    start_trigger()
    yield


app = FastAPI(title="FinTrack API", version="1.0", lifespan=lifespan,
              description="Hierarchical finance management system on MongoDB")
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

for r in (auth, users, accounts, transactions, budgets, approvals, analytics, reports, activity, optimization, recurring, categories):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.exception_handler(DuplicateKeyError)
async def dup(_: Request, e):
    return JSONResponse({"detail": "Duplicate value violates a unique index"}, 409)


@app.exception_handler(WriteError)
async def write_err(_: Request, e):
    return JSONResponse({"detail": "MongoDB schema validation rejected this document"}, 400)


@app.exception_handler(ServerSelectionTimeoutError)
async def no_db(_: Request, e):
    return JSONResponse({"detail": "Cannot reach MongoDB. Is the database running?"}, 503)


@app.exception_handler(OperationFailure)
async def op_fail(_: Request, e):
    msg = str(e)
    if "replica set" in msg.lower() or "Transaction numbers" in msg:
        msg = "MongoDB must run as a replica set for transactions (see README)."
    return JSONResponse({"detail": msg[:300]}, 500)
