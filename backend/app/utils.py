import uuid
from datetime import datetime, timezone
from .db import audit_logs, notifications

HIDDEN = {"passwordHash", "resetTokenHash", "resetTokenExpires"}


def new_id(prefix):
    return f"{prefix}{uuid.uuid4().hex[:8].upper()}"


def now():
    return datetime.now(timezone.utc)


def to_dt(d):
    """date / datetime -> timezone-aware UTC datetime at the given day."""
    if isinstance(d, datetime):
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


def clean(o):
    """Make Mongo documents JSON friendly and strip secrets."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items() if k not in HIDDEN}
    if isinstance(o, list):
        return [clean(v) for v in o]
    if isinstance(o, datetime):
        return o.astimezone(timezone.utc).isoformat()
    if isinstance(o, float):
        return round(o, 2)
    return o


def audit(actor_id, action, target_type=None, target_id=None, details=None, session=None, ip=None):
    audit_logs.insert_one({"_id": new_id("LOG"), "actorId": actor_id, "action": action,
                           "targetType": target_type, "targetId": target_id,
                           "details": details or {}, "ip": ip, "createdAt": now()}, session=session)


def notify(user_id, title, message, ntype="info", link=None, session=None):
    notifications.insert_one({"_id": new_id("NOT"), "userId": user_id, "title": title, "message": message,
                              "type": ntype, "link": link, "read": False, "createdAt": now()}, session=session)


def diff(before, after, fields):
    return {f: {"from": before.get(f), "to": after.get(f)} for f in fields if before.get(f) != after.get(f)}
