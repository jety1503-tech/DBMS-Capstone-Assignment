"""MongoDB connection, collections, JSON-schema validators and indexes."""
from pymongo import MongoClient, ASCENDING, DESCENDING
from .config import MONGO_URI, DB_NAME
from .constants import ROLE_ORDER, ROLE_DEFS, EXPENSE_CATEGORIES, INCOME_CATEGORIES

client = MongoClient(MONGO_URI, tz_aware=True, serverSelectionTimeoutMS=5000)
db = client[DB_NAME]

users = db["users"]
roles = db["roles"]
accounts = db["accounts"]
transactions = db["transactions"]
categories = db["categories"]
budgets = db["budgets"]
goals = db["savings_goals"]
approvals = db["approval_requests"]
notifications = db["notifications"]
audit_logs = db["audit_logs"]
recurring = db["recurring_transactions"]
reports = db["reports"]
revoked_tokens = db["revoked_tokens"]  # logout blacklist, auto-expired by a TTL index

NUM = ["int", "long", "double", "decimal"]


def _schema(required, props):
    return {"$jsonSchema": {"bsonType": "object", "required": required, "properties": props}}


VALIDATORS = {
    "users": _schema(
        ["name", "email", "passwordHash", "role", "status", "createdAt"],
        {"name": {"bsonType": "string", "minLength": 2},
         "email": {"bsonType": "string", "pattern": "^.+@.+\\..+$"},
         "role": {"enum": ROLE_ORDER},
         "parentUserId": {"bsonType": ["string", "null"]},
         "hierarchyPath": {"bsonType": "array", "items": {"bsonType": "string"}},
         "status": {"enum": ["active", "inactive"]}}),
    "accounts": _schema(
        ["userId", "accountName", "accountType", "balance", "currency", "status"],
        {"userId": {"bsonType": "string"},
         "accountType": {"enum": ["bank", "wallet", "cash", "investment"]},
         "balance": {"bsonType": NUM, "minimum": 0},
         "currency": {"bsonType": "string"},
         "status": {"enum": ["active", "inactive"]}}),
    "transactions": _schema(
        ["userId", "accountId", "type", "amount", "date", "status"],
        {"userId": {"bsonType": "string"}, "accountId": {"bsonType": "string"},
         "type": {"enum": ["income", "expense", "transfer"]},
         "amount": {"bsonType": NUM, "minimum": 0.01},
         "date": {"bsonType": "date"},
         "payment": {"bsonType": "object"},
         "status": {"enum": ["completed", "pending", "rejected", "reversed"]}}),
    "budgets": _schema(
        ["userId", "category", "monthlyLimit", "month", "year", "spent"],
        {"monthlyLimit": {"bsonType": NUM, "minimum": 1},
         "month": {"bsonType": ["int", "long"], "minimum": 1, "maximum": 12},
         "year": {"bsonType": ["int", "long"], "minimum": 2000}}),
    "approval_requests": _schema(
        ["submittedBy", "assignedTo", "transactionId", "amount", "status"],
        {"amount": {"bsonType": NUM, "minimum": 0.01},
         "status": {"enum": ["pending", "approved", "rejected"]},
         "history": {"bsonType": "array"}}),
    "savings_goals": _schema(
        ["userId", "name", "targetAmount", "savedAmount"],
        {"targetAmount": {"bsonType": NUM, "minimum": 1}, "savedAmount": {"bsonType": NUM, "minimum": 0}}),
}

INDEXES = {
    users: [([("email", ASCENDING)], {"unique": True}), ([("hierarchyPath", ASCENDING)], {}),
            ([("parentUserId", ASCENDING)], {}), ([("role", ASCENDING), ("status", ASCENDING)], {})],
    roles: [],
    accounts: [([("userId", ASCENDING), ("status", ASCENDING)], {})],
    transactions: [([("userId", ASCENDING), ("date", DESCENDING)], {}),
                   ([("accountId", ASCENDING), ("date", DESCENDING)], {}),
                   ([("userId", ASCENDING), ("type", ASCENDING), ("status", ASCENDING), ("category", ASCENDING)], {}),
                   ([("status", ASCENDING), ("type", ASCENDING), ("date", DESCENDING)], {})],
    categories: [([("name", ASCENDING)], {"unique": True})],
    budgets: [([("userId", ASCENDING), ("category", ASCENDING), ("month", ASCENDING), ("year", ASCENDING)],
               {"unique": True})],
    goals: [([("userId", ASCENDING)], {})],
    approvals: [([("submittedBy", ASCENDING), ("createdAt", DESCENDING)], {}),
                ([("assignedTo", ASCENDING), ("status", ASCENDING)], {}),
                ([("status", ASCENDING)], {})],
    notifications: [([("userId", ASCENDING), ("read", ASCENDING), ("createdAt", DESCENDING)], {})],
    audit_logs: [([("actorId", ASCENDING), ("createdAt", DESCENDING)], {}), ([("action", ASCENDING)], {})],
    recurring: [([("userId", ASCENDING), ("active", ASCENDING), ("nextRunDate", ASCENDING)], {})],
    reports: [([("generatedBy", ASCENDING), ("createdAt", DESCENDING)], {})],
    revoked_tokens: [([("expiresAt", ASCENDING)], {"expireAfterSeconds": 0})],
}


def init_db():
    """Create collections (needed before multi-document transactions), validators, indexes, base data."""
    existing = db.list_collection_names()
    all_names = ["users", "roles", "accounts", "transactions", "categories", "budgets", "savings_goals",
                 "approval_requests", "notifications", "audit_logs", "recurring_transactions", "reports",
                 "revoked_tokens"]
    for name in all_names:
        v = VALIDATORS.get(name)
        if name not in existing:
            db.create_collection(name, **({"validator": v} if v else {}))
        elif v:
            db.command("collMod", name, validator=v)
    for coll, specs in INDEXES.items():
        for keys, opts in specs:
            coll.create_index(keys, **opts)
    seed_base_data()


def seed_base_data():
    if roles.count_documents({}) == 0:
        roles.insert_many([{"_id": r, **ROLE_DEFS[r]} for r in ROLE_ORDER])
    if categories.count_documents({}) == 0:
        docs = [{"_id": f"CAT{i + 1:03d}", "name": n, "type": "expense"} for i, n in enumerate(EXPENSE_CATEGORIES)]
        docs += [{"_id": f"CAT{len(docs) + i + 1:03d}", "name": n, "type": "income"}
                 for i, n in enumerate(INCOME_CATEGORIES)]
        categories.insert_many(docs)
