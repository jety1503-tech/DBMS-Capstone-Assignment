"""Role hierarchy, permissions and approval limits (configurable project rules)."""

ROLE_ORDER = ["super_admin", "admin", "manager", "supervisor", "member"]
LEVEL = {r: i + 1 for i, r in enumerate(ROLE_ORDER)}


def next_role(role):
    i = ROLE_ORDER.index(role)
    return ROLE_ORDER[i + 1] if i + 1 < len(ROLE_ORDER) else None


_BASE = ["approval:submit"]
ROLE_DEFS = {
    "super_admin": dict(level=1, label="Super Admin", approvalLimit=None, canApprove=True,
                        description="Controls the entire platform",
                        permissions=["user:create", "user:manage", "analytics:team", "analytics:global",
                                     "approval:review", "approval:monitor", "audit:team", "audit:global",
                                     "db:optimize", "category:manage", "report:team"]),
    "admin": dict(level=2, label="Admin", approvalLimit=100000, canApprove=True,
                  description="Manages assigned branches or teams",
                  permissions=_BASE + ["user:create", "user:manage", "analytics:team", "approval:review",
                                       "approval:monitor", "audit:team", "db:optimize", "category:manage",
                                       "report:team"]),
    "manager": dict(level=3, label="Manager", approvalLimit=25000, canApprove=True,
                    description="Manages a group of users",
                    permissions=_BASE + ["user:create", "user:manage", "analytics:team", "approval:review",
                                         "approval:monitor", "audit:team", "report:team"]),
    "supervisor": dict(level=4, label="Supervisor", approvalLimit=5000, canApprove=True,
                       description="Monitors and approves assigned activities",
                       permissions=_BASE + ["user:create", "user:manage", "analytics:team", "approval:review",
                                            "approval:monitor"]),
    "member": dict(level=5, label="Member", approvalLimit=0, canApprove=False,
                   description="Manages personal financial records",
                   permissions=list(_BASE)),
}

EXPENSE_CATEGORIES = ["Food", "Groceries", "Transport", "Rent", "Utilities", "Shopping", "Entertainment",
                      "Healthcare", "Education", "Travel", "Insurance", "Subscriptions", "Office Supplies",
                      "Business Meals"]
INCOME_CATEGORIES = ["Salary", "Freelance", "Bonus", "Investments", "Interest", "Gifts"]
