"""
Business logic written as explicit backend functions.
This is the MongoDB equivalent of PL/SQL procedures and functions:
  - variables / IF-ELSE / loops / cursors  -> ordinary Python code
  - procedures  -> transfer_funds(), approve_expense(), reject_expense(), process_recurring()
  - functions   -> calculate_balance(), calculate_spending()
  - exception handling -> HTTPException + automatic rollback of the transaction
"""
import calendar
from datetime import datetime, timezone
from fastapi import HTTPException
from .db import client, users, accounts, transactions, budgets, approvals, categories, recurring
from .security import role_def
from .utils import new_id, now, to_dt, audit, notify, diff


def money(x):
    return round(float(x), 2)


def run_in_txn(fn):
    """Run fn(session) as ONE multi-document MongoDB transaction (commit, or roll everything back)."""
    with client.start_session() as s:
        return s.with_transaction(lambda sess: fn(sess))


# ------------------------------------------------------------------ small helpers
def get_account(user_id, account_id, session=None):
    acc = accounts.find_one({"_id": account_id, "userId": user_id, "status": "active"}, session=session)
    if not acc:
        raise HTTPException(404, "Account not found or inactive")
    return acc


def validate_category(name, ttype):
    if not categories.find_one({"name": name, "type": ttype}):
        raise HTTPException(400, f"Unknown {ttype} category '{name}'")


def adjust_balance(session, account_id, delta):
    """Atomic conditional update: a balance can never go below zero."""
    flt = {"_id": account_id, "status": "active"}
    if delta < 0:
        flt["balance"] = {"$gte": -delta}
    res = accounts.update_one(flt, {"$inc": {"balance": delta}, "$set": {"updatedAt": now()}}, session=session)
    if res.modified_count != 1:
        raise HTTPException(400, "Insufficient funds or inactive account")


def update_budget_spent(session, user_id, category, date, delta):
    budgets.update_one({"userId": user_id, "category": category, "month": date.month, "year": date.year},
                       {"$inc": {"spent": delta}}, session=session)


def apply_effect(session, txn, sign):
    """sign=+1 applies a transaction to balances/budgets, sign=-1 undoes it. Only completed income/expense count."""
    if txn["status"] != "completed" or txn["type"] == "transfer":
        return
    amt = txn["amount"]
    if txn["type"] == "income":
        adjust_balance(session, txn["accountId"], sign * amt)
    else:
        adjust_balance(session, txn["accountId"], -sign * amt)
        update_budget_spent(session, txn["userId"], txn["category"], txn["date"], sign * amt)


def check_budget_alert(user_id, category, date):
    """Overspending alerts: notify at 80% (warning) and 100% (exceeded), once per level."""
    b = budgets.find_one({"userId": user_id, "category": category, "month": date.month, "year": date.year})
    if not b:
        return
    pct = b["spent"] / b["monthlyLimit"]
    level = "exceeded" if pct >= 1 else "warning" if pct >= 0.8 else None
    if level and b.get("lastAlert") != level:
        budgets.update_one({"_id": b["_id"]}, {"$set": {"lastAlert": level}})
        text = (f"You have used {pct * 100:.0f}% of your {category} budget "
                f"(Rs {b['spent']:.0f} of Rs {b['monthlyLimit']:.0f}).")
        notify(user_id, "Budget limit exceeded" if level == "exceeded" else "Budget warning", text,
               "budget_alert", "/budgets")
    elif not level and b.get("lastAlert"):
        budgets.update_one({"_id": b["_id"]}, {"$unset": {"lastAlert": ""}})


# ------------------------------------------------------------------ transactions
def record_transaction(user, data, ip=None):
    amount = money(data["amount"])
    get_account(user["_id"], data["accountId"])
    validate_category(data["category"], data["type"])
    ts = now()
    txn = {"_id": new_id("TXN"), "userId": user["_id"], "accountId": data["accountId"], "type": data["type"],
           "category": data["category"], "amount": amount, "description": data.get("description", ""),
           "date": to_dt(data["date"]), "payment": data.get("payment") or {"method": "UPI", "reference": ""},
           "status": "completed", "createdAt": ts, "updatedAt": ts}

    def work(s):
        transactions.insert_one(txn, session=s)
        apply_effect(s, txn, +1)
        audit(user["_id"], "TXN_CREATE", "transaction", txn["_id"],
              {"type": txn["type"], "amount": amount, "category": txn["category"]}, session=s, ip=ip)

    run_in_txn(work)
    if txn["type"] == "expense":
        check_budget_alert(user["_id"], txn["category"], txn["date"])
    return txn


def update_transaction(user, txn_id, changes, ip=None):
    old = transactions.find_one({"_id": txn_id, "userId": user["_id"]})
    if not old:
        raise HTTPException(404, "Transaction not found")
    if old["type"] == "transfer" or old["status"] != "completed":
        raise HTTPException(400, "Only completed income/expense transactions can be edited")
    new = {**old, **{k: v for k, v in changes.items() if v is not None}}
    new["amount"] = money(new["amount"])
    new["date"] = to_dt(new["date"])
    if new["accountId"] != old["accountId"]:
        get_account(user["_id"], new["accountId"])
    validate_category(new["category"], new["type"])
    new["updatedAt"] = now()

    def work(s):
        apply_effect(s, old, -1)
        apply_effect(s, new, +1)
        transactions.replace_one({"_id": txn_id}, new, session=s)
        audit(user["_id"], "TXN_UPDATE", "transaction", txn_id,
              {"changes": diff(old, new, ["amount", "category", "description", "date", "accountId"])},
              session=s, ip=ip)

    run_in_txn(work)
    if new["type"] == "expense":
        check_budget_alert(user["_id"], new["category"], new["date"])
    return new


def reverse_transaction(user, txn_id, ip=None):
    old = transactions.find_one({"_id": txn_id, "userId": user["_id"]})
    if not old:
        raise HTTPException(404, "Transaction not found")
    if old["type"] == "transfer" or old["status"] != "completed":
        raise HTTPException(400, "Only completed income/expense transactions can be reversed")

    def work(s):
        apply_effect(s, old, -1)
        transactions.update_one({"_id": txn_id}, {"$set": {"status": "reversed", "updatedAt": now()}}, session=s)
        audit(user["_id"], "TXN_REVERSE", "transaction", txn_id, {"amount": old["amount"]}, session=s, ip=ip)

    run_in_txn(work)
    if old["type"] == "expense":
        check_budget_alert(user["_id"], old["category"], old["date"])


def transfer_funds(user, from_id, to_id, amount, note="", ip=None):
    """Atomic transfer between two accounts of the same user (multi-document transaction)."""
    amount = money(amount)
    if from_id == to_id:
        raise HTTPException(400, "Source and destination accounts must be different")

    def work(s):
        src = accounts.find_one({"_id": from_id, "userId": user["_id"], "status": "active"}, session=s)
        dst = accounts.find_one({"_id": to_id, "userId": user["_id"], "status": "active"}, session=s)
        if not src or not dst:
            raise HTTPException(404, "Account not found or inactive")
        if src["balance"] < amount:                              # 1. sufficient funds?
            raise HTTPException(400, "Insufficient funds in source account")
        adjust_balance(s, from_id, -amount)                      # 2. debit A
        adjust_balance(s, to_id, amount)                         # 3. credit B
        group, ts = new_id("TRF"), now()
        base = {"userId": user["_id"], "type": "transfer", "category": "Transfer", "amount": amount,
                "date": to_dt(ts), "status": "completed", "transferGroupId": group, "createdAt": ts,
                "updatedAt": ts, "payment": {"method": "Transfer", "reference": group}}
        debit = {**base, "_id": new_id("TXN"), "accountId": from_id, "direction": "debit",
                 "description": note or f"Transfer to {dst['accountName']}"}
        credit = {**base, "_id": new_id("TXN"), "accountId": to_id, "direction": "credit",
                  "description": note or f"Transfer from {src['accountName']}"}
        transactions.insert_many([debit, credit], session=s)     # 4 + 5. debit & credit records
        audit(user["_id"], "TRANSFER", "account", from_id,
              {"to": to_id, "amount": amount, "group": group}, session=s, ip=ip)
        return {"transferGroupId": group, "amount": amount, "from": from_id, "to": to_id}

    return run_in_txn(work)                                      # 6. commit (or rollback on any error)


# ------------------------------------------------------------------ approval workflow
def find_approver(ancestor_ids, amount):
    """Walk the ancestors nearest-first and return the first active one whose approval limit covers amount."""
    skipped = []
    for anc_id in reversed(ancestor_ids):
        anc = users.find_one({"_id": anc_id, "status": "active"})
        if not anc:
            continue
        rd = role_def(anc["role"])
        if not rd.get("canApprove"):
            continue
        limit = rd.get("approvalLimit")
        if limit is None or amount <= limit:
            return anc, skipped
        skipped.append(anc)
    return None, skipped


def submit_expense_request(user, data, ip=None):
    amount = money(data["amount"])
    get_account(user["_id"], data["accountId"])
    validate_category(data["category"], "expense")
    approver, skipped = find_approver(user["hierarchyPath"], amount)
    if not approver:
        raise HTTPException(400, "No authorized approver available for this amount")
    ts = now()
    txn = {"_id": new_id("TXN"), "userId": user["_id"], "accountId": data["accountId"], "type": "expense",
           "category": data["category"], "amount": amount, "description": data.get("description") or data["reason"],
           "date": to_dt(data["date"]), "payment": data.get("payment") or {"method": "UPI", "reference": ""},
           "status": "pending", "createdAt": ts, "updatedAt": ts}
    req = {"_id": new_id("REQ"), "submittedBy": user["_id"], "assignedTo": approver["_id"],
           "assignedRole": approver["role"], "transactionId": txn["_id"], "accountId": data["accountId"],
           "category": data["category"], "amount": amount, "reason": data["reason"], "status": "pending",
           "createdAt": ts, "updatedAt": ts,
           "history": [{"action": "submitted", "by": user["_id"], "at": ts, "note": data["reason"]}]}
    txn["approvalRequestId"] = req["_id"]
    for s_user in skipped:      # IF-ELSE style escalation: limit exceeded -> next authorized level
        req["history"].append({"action": "escalated", "by": "system", "at": ts,
                               "note": f"Amount exceeds {s_user['role']} limit, moved up to {approver['role']}"})

    def work(s):
        transactions.insert_one(txn, session=s)
        approvals.insert_one(req, session=s)
        notify(approver["_id"], "New approval request",
               f"{user['name']} requested Rs {amount:.0f} for {data['category']}.", "approval", "/approvals", session=s)
        audit(user["_id"], "APPROVAL_SUBMIT", "approval_request", req["_id"],
              {"amount": amount, "assignedTo": approver["_id"]}, session=s, ip=ip)

    run_in_txn(work)
    return req


def approve_expense(approver, request_id, note="", ip=None):
    """Approve a pending request. Deducts the money and completes the transaction atomically."""
    def work(s):
        req = approvals.find_one({"_id": request_id}, session=s)
        if not req:
            raise HTTPException(404, "Request not found")
        if req["status"] != "pending":
            raise HTTPException(409, f"Request already {req['status']}")
        if req["submittedBy"] == approver["_id"]:
            raise HTTPException(403, "You cannot approve your own request")
        if req["assignedTo"] != approver["_id"]:
            raise HTTPException(403, "This request is not assigned to you")
        limit = role_def(approver["role"]).get("approvalLimit")
        ts = now()
        if limit is not None and req["amount"] > limit:                       # over my limit -> escalate
            submitter = users.find_one({"_id": req["submittedBy"]}, session=s)
            above = submitter["hierarchyPath"][:submitter["hierarchyPath"].index(approver["_id"])]
            nxt, _ = find_approver(above, req["amount"])
            if not nxt:
                raise HTTPException(400, "Amount exceeds your limit and no higher approver exists")
            approvals.update_one({"_id": request_id}, {
                "$set": {"assignedTo": nxt["_id"], "assignedRole": nxt["role"], "updatedAt": ts},
                "$push": {"history": {"action": "escalated", "by": approver["_id"], "at": ts,
                                      "note": f"Over {approver['role']} limit"}}}, session=s)
            notify(nxt["_id"], "Escalated approval request", f"Rs {req['amount']:.0f} request needs your decision.",
                   "approval", "/approvals", session=s)
            audit(approver["_id"], "APPROVAL_ESCALATE", "approval_request", request_id, {"to": nxt["_id"]}, session=s, ip=ip)
            return {"result": "escalated", "assignedTo": nxt["_id"]}
        res = approvals.update_one(
            {"_id": request_id, "status": "pending", "assignedTo": approver["_id"]},
            {"$set": {"status": "approved", "decidedBy": approver["_id"], "decidedAt": ts,
                      "decisionNote": note, "updatedAt": ts},
             "$push": {"history": {"action": "approved", "by": approver["_id"], "at": ts, "note": note}}}, session=s)
        if res.modified_count != 1:
            raise HTTPException(409, "Request was changed by someone else")
        txn = transactions.find_one({"_id": req["transactionId"]}, session=s)
        transactions.update_one({"_id": txn["_id"]}, {"$set": {"status": "completed", "updatedAt": ts}}, session=s)
        txn["status"] = "completed"
        apply_effect(s, txn, +1)           # raises 400 (and rolls back everything) if funds are insufficient
        notify(req["submittedBy"], "Request approved", f"Your Rs {req['amount']:.0f} {req['category']} "
               f"request was approved.", "approval", "/approvals", session=s)
        audit(approver["_id"], "APPROVAL_APPROVE", "approval_request", request_id,
              {"amount": req["amount"], "submittedBy": req["submittedBy"]}, session=s, ip=ip)
        return {"result": "approved", "txn": txn}

    out = run_in_txn(work)
    if out["result"] == "approved":
        t = out["txn"]
        check_budget_alert(t["userId"], t["category"], t["date"])
    return {"result": out["result"]}


def reject_expense(approver, request_id, note="", ip=None):
    def work(s):
        req = approvals.find_one({"_id": request_id}, session=s)
        if not req:
            raise HTTPException(404, "Request not found")
        if req["status"] != "pending":
            raise HTTPException(409, f"Request already {req['status']}")
        if req["submittedBy"] == approver["_id"]:
            raise HTTPException(403, "You cannot reject your own request")
        if req["assignedTo"] != approver["_id"]:
            raise HTTPException(403, "This request is not assigned to you")
        ts = now()
        approvals.update_one({"_id": request_id, "status": "pending"}, {
            "$set": {"status": "rejected", "decidedBy": approver["_id"], "decidedAt": ts,
                     "decisionNote": note, "updatedAt": ts},
            "$push": {"history": {"action": "rejected", "by": approver["_id"], "at": ts, "note": note}}}, session=s)
        transactions.update_one({"_id": req["transactionId"]}, {"$set": {"status": "rejected", "updatedAt": ts}}, session=s)
        notify(req["submittedBy"], "Request rejected", f"Your Rs {req['amount']:.0f} {req['category']} "
               f"request was rejected. {note}", "approval", "/approvals", session=s)
        audit(approver["_id"], "APPROVAL_REJECT", "approval_request", request_id, {"note": note}, session=s, ip=ip)

    run_in_txn(work)
    return {"result": "rejected"}


# ------------------------------------------------------------------ "functions"
def calculate_balance(user_id):
    r = list(accounts.aggregate([{"$match": {"userId": user_id, "status": "active"}},
                                 {"$group": {"_id": None, "total": {"$sum": "$balance"}}}]))
    return r[0]["total"] if r else 0


def calculate_spending(user_ids, month, year):
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone.utc)
    r = list(transactions.aggregate([
        {"$match": {"userId": {"$in": user_ids}, "type": "expense", "status": "completed",
                    "date": {"$gte": start, "$lt": end}}},
        {"$group": {"_id": None, "total": {"$sum": "$amount"}}}]))
    return r[0]["total"] if r else 0


# ------------------------------------------------------------------ recurring (cursor + loop)
def add_period(d, freq):
    if freq == "weekly":
        from datetime import timedelta
        return d + timedelta(days=7)
    months = 1 if freq == "monthly" else 12
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    return d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1]))


def process_recurring(user, ip=None):
    results = []
    today = to_dt(datetime.now(timezone.utc))
    cursor = recurring.find({"userId": user["_id"], "active": True, "nextRunDate": {"$lte": today}})
    for r in cursor:                                   # iterate a cursor like a PL/SQL cursor loop
        guard = 0
        while r["nextRunDate"] <= today and guard < 24:
            try:
                record_transaction(user, {"accountId": r["accountId"], "type": r["type"], "category": r["category"],
                                          "amount": r["amount"], "description": r["description"] + " (recurring)",
                                          "date": r["nextRunDate"]}, ip=ip)
                results.append({"id": r["_id"], "status": "created", "date": r["nextRunDate"]})
            except HTTPException as e:                 # exception handling
                results.append({"id": r["_id"], "status": "failed", "reason": e.detail})
                break
            r["nextRunDate"] = add_period(r["nextRunDate"], r["frequency"])
            guard += 1
        recurring.update_one({"_id": r["_id"]}, {"$set": {"nextRunDate": r["nextRunDate"], "lastRunAt": now()}})
    return results
