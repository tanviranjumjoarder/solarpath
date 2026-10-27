from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import ROLES, User
from ..security import hash_password, verify_password


def create_user(s: Session, username: str, password: str, role: str) -> User:
    if role not in ROLES:
        raise ValueError(f"unknown role {role}")
    u = User(username=username, role=role, pw_hash=hash_password(password))
    s.add(u)
    s.flush()
    return u


def authenticate(s: Session, username: str, password: str) -> User | None:
    u = s.scalar(select(User).where(User.username == username))
    # Hash even for unknown users so response time does not reveal which names exist.
    ok = verify_password(password, u.pw_hash if u else hash_password("x"))
    return u if (u and ok) else None
