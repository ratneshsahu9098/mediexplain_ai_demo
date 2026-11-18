"""Account roles used by the delivery module.

Roles are stored as plain strings for portability (SQLite in tests, PostgreSQL in
production) and validated against this list. The delivery module shares the
existing user accounts with report analysis; a customer is the default role.
"""

from __future__ import annotations

ROLE_CUSTOMER = "customer"
ROLE_PHARMACY = "pharmacy"
ROLE_RIDER = "rider"
ROLE_ADMIN = "admin"

ALL_ROLES: tuple[str, ...] = (ROLE_CUSTOMER, ROLE_PHARMACY, ROLE_RIDER, ROLE_ADMIN)


def is_valid_role(value: str | None) -> bool:
    return value in ALL_ROLES
