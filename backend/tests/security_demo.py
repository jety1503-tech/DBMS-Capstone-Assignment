"""
Demonstrates validation, security and transaction behaviour against a RUNNING API.
    python tests/security_demo.py            (API at http://localhost:8000, data loaded with seed.py)
Prints PASS/FAIL for each intentionally invalid or unauthorized case.
"""
import sys
import requests

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
PW = "Password@123"
results = []


def call(method, path, token=None, **kw):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    return requests.request(method, BASE + path, headers=h, timeout=30, **kw)


def login(email, pw=PW):
    r = call("POST", "/api/auth/login", json={"email": email, "password": pw})
    return (r.json().get("token"), r.json().get("user")) if r.ok else (None, None)


def check(name, cond, extra=""):
    results.append(cond)
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}")


sa_t, sa = login("superadmin@fintrack.com")
ad_t, ad = login("admin1@fintrack.com")
mg_t, mg = login("manager1@fintrack.com")
sp_t, sp = login("supervisor1@fintrack.com")
mb_t, mb = login("member1@fintrack.com")
check("Valid logins for all five roles", all([sa_t, ad_t, mg_t, sp_t, mb_t]))

print("\n--- Authentication ---")
check("Wrong password rejected (401)", call("POST", "/api/auth/login", json={"email": "member1@fintrack.com", "password": "wrong"}).status_code == 401)
check("No token rejected (401)", call("GET", "/api/accounts").status_code == 401)
check("Tampered token rejected (401)", call("GET", "/api/accounts", token=mb_t[:-4] + "abcd").status_code == 401)
check("Duplicate email rejected (409)", call("POST", "/api/auth/register", json={"name": "Dup User", "email": "member1@fintrack.com", "password": "Password1"}).status_code == 409)
check("Weak password rejected (422)", call("POST", "/api/auth/register", json={"name": "Weak User", "email": "weak@fintrack.com", "password": "abcdefgh"}).status_code == 422)

print("\n--- Hierarchy and authorization ---")
check("Member cannot create users (403)", call("POST", "/api/users", mb_t, json={"name": "X Y", "email": "x1@fintrack.com", "password": "Password1"}).status_code == 403)
check("Manager cannot create an admin (403)", call("POST", "/api/users", mg_t, json={"name": "Bad Admin", "email": "bad@fintrack.com", "password": "Password1", "role": "admin"}).status_code == 403)
check("Manager cannot modify his Admin (404 hidden)", call("PATCH", f"/api/users/{ad['_id']}/status", mg_t, json={"status": "inactive"}).status_code == 404)
check("Member cannot list users (403)", call("GET", "/api/users", mb_t).status_code == 403)
check("User cannot change own role (403)", call("PUT", "/api/auth/me", mb_t, json={"name": "Member One", "role": "super_admin"}).status_code == 403)
check("Admin cannot deactivate self (403)", call("PATCH", f"/api/users/{ad['_id']}/status", ad_t, json={"status": "inactive"}).status_code in (403,))
check("Member cannot read another user's accounts (404)", call("GET", f"/api/accounts?userId={sp['_id']}", mb_t).status_code == 404)
check("Member cannot use team analytics (403)", call("GET", "/api/analytics/summary?scope=team", mb_t).status_code == 403)
check("Member cannot open DB tools (403)", call("GET", "/api/optimization/indexes", mb_t).status_code == 403)
created = call("POST", "/api/users", mg_t, json={"name": "Test Supervisor", "email": f"tsup{len(results)}@fintrack.com", "password": "Password1"})
check("Manager creates a supervisor (201)", created.status_code == 201, created.json().get("role", ""))
if created.status_code == 201:
    check("Hierarchy path stored", created.json()["hierarchyPath"][-1] == mg["_id"])

print("\n--- Validation ---")
accs = call("GET", "/api/accounts", mb_t).json()
a1 = accs[0]
base = {"accountId": a1["_id"], "type": "expense", "category": "Food", "description": "t", "date": "2026-11-01"}
check("Negative amount rejected (422)", call("POST", "/api/transactions", mb_t, json={**base, "amount": -50}).status_code == 422)
check("Zero amount rejected (422)", call("POST", "/api/transactions", mb_t, json={**base, "amount": 0}).status_code == 422)
check("Missing field rejected (422)", call("POST", "/api/transactions", mb_t, json={"amount": 10}).status_code == 422)
check("Future date rejected (422)", call("POST", "/api/transactions", mb_t, json={**base, "amount": 10, "date": "2030-01-01"}).status_code == 422)
check("Unknown category rejected (400)", call("POST", "/api/transactions", mb_t, json={**base, "amount": 10, "category": "Nonsense"}).status_code == 400)
check("Someone else's account rejected (404)", call("POST", "/api/transactions", mb_t, json={**base, "amount": 10, "accountId": call("GET", "/api/accounts", sp_t).json()[0]["_id"]}).status_code == 404)

print("\n--- Atomic transfer (multi-document transaction) ---")
two = [u for u in (login(f"member{i}@fintrack.com") for i in range(1, 36)) if u[0] and len(call("GET", "/api/accounts", u[0]).json()) >= 2]
if two:
    t, _ = two[0]
    A, B = call("GET", "/api/accounts", t).json()[:2]
    before = (A["balance"], B["balance"])
    r = call("POST", "/api/accounts/transfer", t, json={"fromAccountId": A["_id"], "toAccountId": B["_id"], "amount": 10})
    A2, B2 = call("GET", "/api/accounts", t).json()[:2]
    check("Transfer commits both sides", r.ok and round(A2["balance"] - (before[0] - 10), 2) == 0 and round(B2["balance"] - (before[1] + 10), 2) == 0)
    r = call("POST", "/api/accounts/transfer", t, json={"fromAccountId": A["_id"], "toAccountId": B["_id"], "amount": 9_000_000})
    A3, B3 = call("GET", "/api/accounts", t).json()[:2]
    check("Over-balance transfer rejected, nothing changed (rollback)", r.status_code == 400 and A3["balance"] == A2["balance"] and B3["balance"] == B2["balance"])
    check("Transfer to same account rejected (400)", call("POST", "/api/accounts/transfer", t, json={"fromAccountId": A["_id"], "toAccountId": A["_id"], "amount": 5}).status_code == 400)
else:
    print("(skipped: no member with two accounts)")

print("\n--- Approval workflow ---")
sub_t, sub = login("member2@fintrack.com")
acc = call("GET", "/api/accounts", sub_t).json()[0]
body = {"accountId": acc["_id"], "category": "Travel", "amount": 1000, "reason": "Client visit", "date": "2026-11-20"}
small = call("POST", "/api/approvals", sub_t, json=body).json()
check("Small request goes to the supervisor", small.get("assignedRole") == "supervisor", small.get("assignedRole", ""))
big = call("POST", "/api/approvals", sub_t, json={**body, "amount": 12000}).json()
check("Request above Rs 5,000 is escalated to the manager", big.get("assignedRole") == "manager", big.get("assignedRole", ""))
huge = call("POST", "/api/approvals", sub_t, json={**body, "amount": 60000}).json()
check("Request above Rs 25,000 is escalated to the admin", huge.get("assignedRole") == "admin", huge.get("assignedRole", ""))
check("Submitter cannot approve own request (403)", call("POST", f"/api/approvals/{small['_id']}/approve", sub_t, json={}).status_code == 403)
r = call("POST", f"/api/approvals/{small['_id']}/approve", mg_t, json={})
check("Wrong approver rejected (403)", r.status_code in (403,))
parent_sup = call("GET", f"/api/users/{small['assignedTo']}", sa_t).json()
tok, _ = login(parent_sup["email"])
bal_before = call("GET", "/api/accounts", sub_t).json()[0]["balance"]
r = call("POST", f"/api/approvals/{small['_id']}/approve", tok, json={"note": "ok"})
bal_after = call("GET", "/api/accounts", sub_t).json()[0]["balance"]
check("Assigned supervisor approves; balance reduced", r.ok and round(bal_before - bal_after, 2) == 1000)
check("Approving twice rejected (409)", call("POST", f"/api/approvals/{small['_id']}/approve", tok, json={}).status_code == 409)
r = call("POST", f"/api/approvals/{big['_id']}/reject", tok, json={})
check("Supervisor cannot decide a request assigned above him (403)", r.status_code == 403)

print("\n--- Analytics / optimization smoke tests ---")
for p in ("summary?scope=global", "monthly?scope=team", "categories?scope=team&limit=5", "comparison?scope=team", "users?scope=team",
          "teams", "budget-utilization?scope=team", "approval-stats?scope=team", "role-distribution", "top-expenses?scope=me"):
    tok = sa_t if "global" in p else mg_t
    r = call("GET", f"/api/analytics/{p}", tok)
    check(f"analytics/{p}", r.ok, str(r.status_code))
r = call("POST", "/api/optimization/compare", sa_t)
check("explain('executionStats') comparison", r.ok)
if r.ok:
    for row in r.json()["results"]:
        if "withIndex" in row:
            print("   ", row["query"], "| scan docs:", row["withoutIndex"]["docsExamined"], "->", row["withIndex"]["docsExamined"], "(index)")

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
