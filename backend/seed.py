"""
Generates a meaningful dataset of ~785 documents with Faker:
  python seed.py              # wipe + load the demo data
  python seed.py --bulk 50000 # ALSO add extra transactions for index/explain performance demos
  python seed.py --remove-bulk
Every seeded user has the password:  Password@123
"""
import argparse
import random
from datetime import datetime, timedelta, timezone
from faker import Faker
from app.db import (init_db, db, users, accounts, transactions, categories, budgets, goals, approvals,
                    notifications, audit_logs, recurring, reports)
from app.constants import ROLE_DEFS
from app.security import hash_password, make_user_doc, load_roles
from app.utils import new_id
from app.routers.analytics import summary_data, categories_data, monthly_data, ranking_data

fake = Faker("en_IN")
Faker.seed(42)
random.seed(42)
TODAY = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
PASSWORD = "Password@123"

EXPENSE = {  # category: (min, max, descriptions)
    "Food": (150, 1200, ["Lunch at cafe", "Dinner with friends", "Zomato order", "Swiggy order", "Restaurant"]),
    "Groceries": (500, 4000, ["BigBasket order", "Weekly vegetables", "Supermarket"]),
    "Transport": (50, 1500, ["Uber ride", "Metro card recharge", "Petrol", "Auto fare"]),
    "Rent": (8000, 25000, ["Monthly rent", "PG rent"]),
    "Utilities": (400, 3500, ["Electricity bill", "Internet bill", "Water bill", "Mobile recharge"]),
    "Shopping": (500, 9000, ["Amazon order", "Clothes", "Shoes", "Electronics accessory"]),
    "Entertainment": (200, 2500, ["Movie tickets", "Concert", "Gaming"]),
    "Healthcare": (300, 6000, ["Pharmacy", "Doctor consultation", "Lab tests"]),
    "Education": (1000, 12000, ["Online course", "Books", "Exam fees"]),
    "Travel": (1500, 15000, ["Train tickets", "Flight booking", "Hotel stay"]),
    "Insurance": (1500, 9000, ["Health insurance premium", "Vehicle insurance"]),
    "Subscriptions": (99, 999, ["Netflix", "Spotify", "Cloud storage", "Prime"]),
    "Office Supplies": (200, 3000, ["Stationery", "Printer ink", "Desk accessories"]),
    "Business Meals": (500, 5000, ["Client lunch", "Team dinner", "Meeting snacks"]),
}
INCOME = {"Salary": ["Monthly salary"], "Freelance": ["Freelance project"], "Bonus": ["Performance bonus"],
          "Investments": ["Dividend payout", "Mutual fund redemption"], "Interest": ["Savings interest"],
          "Gifts": ["Gift received"]}
SALARY = {"super_admin": (150000, 250000), "admin": (100000, 180000), "manager": (70000, 120000),
          "supervisor": (45000, 80000), "member": (20000, 60000)}
METHODS = ["UPI", "Card", "Cash", "NetBanking", "Wallet"]
ACC_NAMES = {"bank": ["HDFC Savings", "SBI Salary Account", "ICICI Savings", "Axis Bank Account"],
             "wallet": ["Paytm Wallet", "PhonePe Wallet", "Amazon Pay"], "cash": ["Cash in Hand"],
             "investment": ["Zerodha Investments"]}


def dt_back(min_days, max_days):
    return TODAY - timedelta(days=random.randint(min_days, max_days))


def rnd_round(x, step=50):
    return int(round(x / step) * step)


def build_users():
    pw = hash_password(PASSWORD)
    docs, by_role = [], {r: [] for r in ROLE_DEFS}

    def add(role, n, parent):
        label = role.replace("_", "")
        email = f"{label}{n}@fintrack.com" if role != "super_admin" else "superadmin@fintrack.com"
        d = make_user_doc(fake.name(), email, PASSWORD, role, parent, fake.phone_number()[:15], password_hash=pw)
        d["createdAt"] = TODAY - timedelta(days=random.randint(240, 300))
        d["lastLoginAt"] = TODAY - timedelta(days=random.randint(0, 20))
        docs.append(d)
        by_role[role].append(d)
        return d
    sa = add("super_admin", 1, None)
    for i in range(2):
        a = add("admin", i + 1, sa)
        for j in range(2):
            m = add("manager", len(by_role["manager"]) + 1, a)
            for k in range(2):
                add("supervisor", len(by_role["supervisor"]) + 1, m)
    for i in range(35):
        add("member", i + 1, by_role["supervisor"][i % 8])
    return docs, by_role


def build_accounts(user_docs):
    accs = []
    for u in user_docs:
        t = "bank"
        accs.append({"_id": new_id("ACC"), "userId": u["_id"], "accountName": random.choice(ACC_NAMES[t]),
                     "accountType": t, "balance": 0.0, "currency": "INR", "status": "active",
                     "createdAt": u["createdAt"], "updatedAt": u["createdAt"]})
    two = random.sample(user_docs, 20)       # 20 users get a second account -> 70 accounts
    for u in two:
        t = random.choice(["wallet", "cash", "investment"])
        accs.append({"_id": new_id("ACC"), "userId": u["_id"], "accountName": random.choice(ACC_NAMES[t]),
                     "accountType": t, "balance": 0.0, "currency": "INR", "status": "active",
                     "createdAt": u["createdAt"], "updatedAt": u["createdAt"]})
    return accs, two


def payment():
    m = random.choice(METHODS)
    return {"method": m, "reference": f"{m[:3].upper()}{random.randint(10**8, 10**9 - 1)}"}


def txn(user, acc, ttype, cat, amount, desc, date, status="completed"):
    return {"_id": new_id("TXN"), "userId": user["_id"], "accountId": acc["_id"], "type": ttype, "category": cat,
            "amount": float(amount), "description": desc, "date": date, "payment": payment(), "status": status,
            "createdAt": date, "updatedAt": date}


def find_approver(user, amount, umap):
    skipped = []
    for anc_id in reversed(user["hierarchyPath"]):
        anc = umap[anc_id]
        rd = ROLE_DEFS[anc["role"]]
        if not rd["canApprove"]:
            continue
        if rd["approvalLimit"] is None or amount <= rd["approvalLimit"]:
            return anc, skipped
        skipped.append(anc)
    return None, skipped


def main(bulk=0, remove_bulk=False):
    init_db()
    load_roles()
    if remove_bulk:
        print("removed", transactions.delete_many({"bulk": True}).deleted_count, "bulk transactions")
        return
    for c in (users, accounts, transactions, budgets, goals, approvals, notifications, audit_logs, recurring, reports):
        c.delete_many({})

    user_docs, by_role = build_users()
    umap = {u["_id"]: u for u in user_docs}
    accs, two_acc_users = build_accounts(user_docs)
    acc_by_user = {}
    for a in accs:
        acc_by_user.setdefault(a["userId"], []).append(a)

    txns = []
    # ---- regular income / expense (228)
    forced_users = by_role["member"][:6] + by_role["supervisor"][:2] + by_role["manager"][:1]
    forced_cats = ["Food", "Transport", "Shopping", "Groceries"]
    for _ in range(228):
        u = random.choice(user_docs)
        acc = random.choice(acc_by_user[u["_id"]])
        date = dt_back(0, 60) if random.random() < 0.45 else dt_back(0, 240)
        if random.random() < 0.3:      # make sure the demo users have spending in the current month
            u = random.choice(forced_users)
            acc = random.choice(acc_by_user[u["_id"]])
            date = TODAY - timedelta(days=random.randint(0, TODAY.day - 1))
            lo, hi, descs = EXPENSE[(c := random.choice(forced_cats))]
            txns.append(txn(u, acc, "expense", c, round(random.uniform(lo, hi), 2), random.choice(descs), date))
            continue
        if random.random() < 0.33:
            cat = random.choices(list(INCOME), weights=[6, 2, 1, 1, 1, 1])[0]
            lo, hi = SALARY[u["role"]] if cat == "Salary" else (500, 15000)
            txns.append(txn(u, acc, "income", cat, rnd_round(random.randint(lo, hi), 100),
                            random.choice(INCOME[cat]), date))
        else:
            cat = random.choice(list(EXPENSE))
            lo, hi, descs = EXPENSE[cat]
            txns.append(txn(u, acc, "expense", cat, round(random.uniform(lo, hi), 2), random.choice(descs), date))
    # ---- transfers (6 pairs = 12 legs)
    for u in random.sample(two_acc_users, 6):
        a, b = acc_by_user[u["_id"]][:2]
        amt, date, gid = rnd_round(random.randint(1000, 8000), 100), dt_back(1, 150), new_id("TRF")
        for acc, direction, other in ((a, "debit", b), (b, "credit", a)):
            t = txn(u, acc, "transfer", "Transfer", amt, f"Transfer {'to' if direction == 'debit' else 'from'} {other['accountName']}", date)
            t.update({"direction": direction, "transferGroupId": gid})
            txns.append(t)
    # ---- approval requests (60) with their linked transactions
    reqs = []
    statuses = ["pending"] * 20 + ["approved"] * 28 + ["rejected"] * 12
    random.shuffle(statuses)
    submitters = [u for u in user_docs if u["role"] == "member"] * 2 + by_role["supervisor"] + by_role["manager"]
    for status in statuses:
        u = random.choice(submitters)
        r = random.random()
        amount = rnd_round(random.uniform(200, 4900) if r < 0.7 else random.uniform(5100, 24000) if r < 0.92
                           else random.uniform(25500, 90000), 10)
        approver, skipped = find_approver(u, amount, umap)
        acc = random.choice(acc_by_user[u["_id"]])
        cat = random.choice(["Business Meals", "Travel", "Office Supplies", "Education", "Shopping", "Healthcare"])
        created = dt_back(0, 10) if status == "pending" else dt_back(5, 120)
        reason = random.choice(["Client meeting expense", "Team offsite", "Equipment purchase", "Training fee",
                                "Travel for project", "Office supplies for team"])
        t = txn(u, acc, "expense", cat, amount, reason, created,
                status={"pending": "pending", "approved": "completed", "rejected": "rejected"}[status])
        req = {"_id": new_id("REQ"), "submittedBy": u["_id"], "assignedTo": approver["_id"],
               "assignedRole": approver["role"], "transactionId": t["_id"], "accountId": acc["_id"], "category": cat,
               "amount": float(amount), "reason": reason, "status": status, "createdAt": created, "updatedAt": created,
               "history": [{"action": "submitted", "by": u["_id"], "at": created, "note": reason}]}
        for s in skipped:
            req["history"].append({"action": "escalated", "by": "system", "at": created,
                                   "note": f"Amount exceeds {s['role']} limit, moved up to {approver['role']}"})
        if status != "pending":
            decided = created + timedelta(days=random.randint(0, 3))
            req.update({"decidedBy": approver["_id"], "decidedAt": decided, "updatedAt": decided,
                        "decisionNote": "Approved" if status == "approved" else "Not justified"})
            req["history"].append({"action": status, "by": approver["_id"], "at": decided, "note": req["decisionNote"]})
            t["updatedAt"] = decided
        t["approvalRequestId"] = req["_id"]
        txns.append(t)
        reqs.append(req)

    # ---- balances: opening balance chosen so every final balance is positive and consistent with history
    net = {}
    for t in txns:
        if t["status"] != "completed":
            continue
        sign = 1 if (t["type"] == "income" or t.get("direction") == "credit") else -1
        net[t["accountId"]] = net.get(t["accountId"], 0) + sign * t["amount"]
    for a in accs:
        opening = random.randint(15000, 120000)
        final = opening + net.get(a["_id"], 0)
        if final < 2000:
            opening += 2000 - final + random.randint(1000, 20000)
        a["balance"] = round(opening + net.get(a["_id"], 0), 2)

    # ---- budgets (60) with spent computed from completed expenses
    spent = {}
    for t in txns:
        if t["type"] == "expense" and t["status"] == "completed":
            k = (t["userId"], t["category"], t["date"].month, t["date"].year)
            spent[k] = spent.get(k, 0) + t["amount"]
    recent = [k for k in spent if (TODAY.year * 12 + TODAY.month) - (k[3] * 12 + k[2]) <= 2]
    random.shuffle(recent)
    forced_keys = [(u["_id"], c, TODAY.month, TODAY.year) for u in forced_users for c in forced_cats]
    keys = forced_keys + [k for k in recent if k not in forced_keys][:60 - len(forced_keys)]
    while len(keys) < 60:
        u = random.choice(user_docs)
        k = (u["_id"], random.choice(list(EXPENSE)), random.choice([TODAY.month, TODAY.month - 1]), TODAY.year)
        if k not in keys:
            keys.append(k)
    bud = []
    for (uid, cat, m, y) in keys:
        s = round(spent.get((uid, cat, m, y), 0), 2)
        limit = max(1000, rnd_round(s * random.uniform(0.8, 1.7), 500)) if s else rnd_round(random.uniform(3000, 10000), 500)
        b = {"_id": new_id("BUD"), "userId": uid, "category": cat, "monthlyLimit": float(limit), "month": m, "year": y,
             "spent": s, "createdAt": datetime(y, m, 1, tzinfo=timezone.utc)}
        pct = s / limit
        if pct >= 1:
            b["lastAlert"] = "exceeded"
        elif pct >= 0.8:
            b["lastAlert"] = "warning"
        bud.append(b)

    # ---- savings goals (40)
    gnames = ["Emergency Fund", "New Laptop", "Goa Trip", "Bike Down Payment", "Wedding Fund", "Higher Studies",
              "Home Renovation", "Phone Upgrade", "Festival Shopping"]
    gl = []
    for i in range(40):
        u = random.choice(user_docs)
        target = rnd_round(random.uniform(20000, 300000), 1000)
        gl.append({"_id": new_id("GOAL"), "userId": u["_id"], "name": random.choice(gnames), "targetAmount": float(target),
                   "savedAmount": float(rnd_round(target * random.uniform(0.05, 1.0), 500)),
                   "deadline": TODAY + timedelta(days=random.randint(30, 400)), "createdAt": dt_back(10, 200)})

    # ---- recurring (20)
    rec = []
    for i in range(20):
        u = random.choice(user_docs)
        acc = acc_by_user[u["_id"]][0]
        if i % 5 == 0:
            ttype, cat, desc, amt = "income", "Salary", "Monthly salary", rnd_round(random.randint(*SALARY[u["role"]]), 100)
        else:
            cat = random.choice(["Rent", "Subscriptions", "Utilities", "Insurance"])
            ttype, desc, amt = "expense", random.choice(EXPENSE[cat][2]), round(random.uniform(*EXPENSE[cat][:2]), 2)
        rec.append({"_id": new_id("REC"), "userId": u["_id"], "accountId": acc["_id"], "type": ttype, "category": cat,
                    "amount": float(amt), "description": desc, "frequency": random.choice(["monthly", "monthly", "weekly"]),
                    "nextRunDate": TODAY + timedelta(days=random.randint(-30, 30)), "active": True, "createdAt": dt_back(30, 200)})

    # ---- notifications (50)
    samples = [("approval", "Request approved", "Your expense request was approved."),
               ("approval", "New approval request", "A team member submitted a request."),
               ("budget_alert", "Budget warning", "You have used 85% of a category budget."),
               ("budget_alert", "Budget limit exceeded", "You crossed a monthly category limit."),
               ("transaction", "Transaction recorded", "A new transaction was added to your account."),
               ("info", "Welcome to FinTrack", "Your account is ready.")]
    nots = []
    for _ in range(50):
        ty, ti, msg = random.choice(samples)
        nots.append({"_id": new_id("NOT"), "userId": random.choice(user_docs)["_id"], "title": ti, "message": msg,
                     "type": ty, "link": "/approvals" if ty == "approval" else None, "read": random.random() < 0.5,
                     "createdAt": TODAY - timedelta(hours=random.randint(1, 24 * 30))})

    # ---- audit logs (100)
    logs = []

    def log(actor, action, ttype=None, tid=None, details=None, when=None):
        logs.append({"_id": new_id("LOG"), "actorId": actor, "action": action, "targetType": ttype, "targetId": tid,
                     "details": details or {}, "ip": f"192.168.1.{random.randint(2, 200)}",
                     "createdAt": when or (TODAY - timedelta(hours=random.randint(1, 24 * 120)))})
    for u in user_docs:
        if u["parentUserId"] and (u["role"] != "member" or random.random() < 0.3):
            log(u["parentUserId"], "USER_CREATE", "user", u["_id"], {"role": u["role"]}, u["createdAt"])
    for t in random.sample(txns, 20):
        log(t["userId"], "TXN_CREATE", "transaction", t["_id"], {"type": t["type"], "amount": t["amount"]}, t["date"])
    for r in random.sample(reqs, 10):
        log(r["submittedBy"], "APPROVAL_SUBMIT", "approval_request", r["_id"], {"amount": r["amount"]}, r["createdAt"])
    for r in [x for x in reqs if x["status"] != "pending"][:10]:
        log(r["decidedBy"], "APPROVAL_APPROVE" if r["status"] == "approved" else "APPROVAL_REJECT",
            "approval_request", r["_id"], {"amount": r["amount"]}, r["decidedAt"])
    for _ in range(4):
        log(random.choice(user_docs)["_id"], "LOGIN_FAILED", "user", None, {"reason": "wrong password"})
    while len(logs) < 100:
        u = random.choice(user_docs)
        log(u["_id"], "LOGIN", "user", u["_id"])
    logs = logs[:100]

    # ---- write everything
    users.insert_many(user_docs)
    accounts.insert_many(accs)
    transactions.insert_many(txns)
    approvals.insert_many(reqs)
    budgets.insert_many(bud)
    goals.insert_many(gl)
    recurring.insert_many(rec)
    notifications.insert_many(nots)
    audit_logs.insert_many(logs)

    # ---- saved reports (10), generated through the real aggregation functions
    rp = []
    plan = [("me", u) for u in random.sample(by_role["member"], 5)] + \
           [("team", u) for u in by_role["supervisor"][:2] + by_role["manager"][:1]] + \
           [("global", by_role["super_admin"][0])] * 2
    for scope, u in plan:
        ids = None if scope == "global" else [u["_id"]] if scope == "me" else \
            [x["_id"] for x in user_docs if u["_id"] in x["hierarchyPath"]]
        rp.append({"_id": new_id("RPT"), "generatedBy": u["_id"], "scope": scope,
                   "title": f"{scope.title()} financial report", "createdAt": dt_back(0, 30),
                   "summary": summary_data(ids), "topCategories": categories_data(ids, limit=5),
                   "monthly": monthly_data(ids, 6), "topSpenders": ranking_data(ids, 5) if scope != "me" else []})
    reports.insert_many(rp)

    if bulk:
        print(f"adding {bulk} bulk transactions for performance tests ...")
        uids = [(u["_id"], acc_by_user[u["_id"]][0]["_id"]) for u in user_docs]
        cats = list(EXPENSE)
        for start in range(0, bulk, 5000):
            batch = []
            for _ in range(min(5000, bulk - start)):
                uid, aid = random.choice(uids)
                d = dt_back(0, 330)
                batch.append({"_id": new_id("TXN"), "userId": uid, "accountId": aid, "type": "expense",
                              "category": random.choice(cats), "amount": float(random.randint(50, 3000)),
                              "description": "bulk test", "date": d, "payment": {"method": "UPI", "reference": ""},
                              "status": "completed", "createdAt": d, "updatedAt": d, "bulk": True})
            transactions.insert_many(batch)

    print("Seed complete. Documents per collection:")
    total = 0
    for n in sorted(db.list_collection_names()):
        c = db[n].count_documents({})
        total += c
        print(f"  {n:26s}{c}")
    print(f"  {'TOTAL':26s}{total}")
    print("Login: superadmin@fintrack.com / admin1@fintrack.com / manager1@fintrack.com / "
          "supervisor1@fintrack.com / member1@fintrack.com   password:", PASSWORD)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--bulk", type=int, default=0)
    p.add_argument("--remove-bulk", action="store_true")
    a = p.parse_args()
    main(a.bulk, a.remove_bulk)
