"""Trigger equivalent: a MongoDB change stream that reacts to new transactions (needs a replica set)."""
import threading
import logging
from datetime import timedelta
from .db import transactions
from .utils import notify, now

log = logging.getLogger("fintrack.triggers")


def _watch():
    try:
        with transactions.watch([{"$match": {"operationType": "insert"}}]) as stream:
            for change in stream:
                t = change["fullDocument"]
                if t["status"] != "completed" or t["type"] == "transfer":
                    continue
                if t["createdAt"] < now() - timedelta(minutes=5):   # ignore bulk-loaded history
                    continue
                verb = "received" if t["type"] == "income" else "spent"
                notify(t["userId"], "Transaction recorded",
                       f"Rs {t['amount']:.2f} {verb} ({t['category']}).", "transaction", "/transactions")
    except Exception as e:  # change streams are unavailable on standalone servers
        log.warning("Change stream trigger stopped: %s", e)


def start_trigger():
    threading.Thread(target=_watch, daemon=True, name="txn-change-stream").start()
