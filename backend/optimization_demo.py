"""Runs the index comparison (collection scan vs index) and saves the numbers for the project report.
    python optimization_demo.py
"""
import json
from app.db import init_db
from app.routers.optimization import run_comparison

init_db()
res = run_comparison()
print(f"Transactions in collection: {res['documentsInTransactions']}\n")
for r in res["results"]:
    print(r["query"])
    if "error" in r:
        print("   error:", r["error"])
        continue
    for k, label in (("withoutIndex", "WITHOUT index"), ("withIndex", "WITH index   ")):
        s = r[k]
        print(f"   {label}: {s['stages']:<28} docsExamined={s['docsExamined']:<7} keysExamined={s['keysExamined']:<6} "
              f"returned={s['nReturned']:<5} time={s['timeMs']} ms")
    print()
with open("optimization_results.json", "w") as f:
    json.dump(res, f, indent=2)
print("Saved to optimization_results.json")
