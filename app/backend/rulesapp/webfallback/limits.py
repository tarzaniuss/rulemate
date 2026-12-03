"""Hard limits in the DB: monthly Tavily credits, daily answers per client. Reservation = atomic conditional upsert
BEFORE the request, in its own short transaction (visible to concurrent requests at once). Postgres only."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .. import models as m
from ..db import get_engine


class WebLimitError(Exception):
    code = "web_limit"


class CreditsExhausted(WebLimitError):
    code = "web_credits_exhausted"


class ClientLimit(WebLimitError):
    code = "web_client_limit"


class RequestCapReached(WebLimitError):
    code = "web_request_cap"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def month_key(now: datetime | None = None) -> str:
    return (now or now_utc()).strftime("%Y-%m")


def day_key(now: datetime | None = None) -> str:
    return (now or now_utc()).strftime("%Y-%m-%d")


def client_hash(ip: str | None, user_agent: str | None) -> str:
    return hashlib.sha256(f"{ip or '?'}|{user_agent or '?'}".encode()).hexdigest()[:32]


def _own_session() -> Session:
    return Session(get_engine(), expire_on_commit=False)


def credits_used(month: str | None = None) -> int:
    with _own_session() as s:
        row = s.get(m.WebCredit, month or month_key())
        return int(row.used) if row else 0


def reserve_credits(n: int, limit: int, month: str | None = None) -> int:
    """Add n to this month's counter only if the total stays <= limit. Returns the new total, else CreditsExhausted."""
    if n <= 0:
        return credits_used(month)
    if n > limit:
        raise CreditsExhausted(f"need {n}, monthly limit {limit}")
    mk = month or month_key()
    stmt = (insert(m.WebCredit).values(month=mk, used=n)
            .on_conflict_do_update(index_elements=[m.WebCredit.month], set_={"used": m.WebCredit.used + n},
                                   where=(m.WebCredit.used + n <= limit))
            .returning(m.WebCredit.used))
    with _own_session() as s:
        row = s.execute(stmt).first()
        s.commit()
    if row is None:
        raise CreditsExhausted(f"monthly limit {limit} reached")
    return int(row[0])


def release_credits(n: int, month: str | None = None) -> None:
    if n <= 0:
        return
    with _own_session() as s:
        s.execute(update(m.WebCredit).where(m.WebCredit.month == (month or month_key()))
                  .values(used=m.WebCredit.used - n).execution_options(synchronize_session=False))
        s.execute(update(m.WebCredit).where(m.WebCredit.used < 0).values(used=0))
        s.commit()


def client_used(client: str, day: str | None = None) -> int:
    with _own_session() as s:
        row = s.get(m.WebClientUsage, (day or day_key(), client))
        return int(row.used) if row else 0


def reserve_client(client: str, limit: int, day: str | None = None) -> int:
    dk = day or day_key()
    if limit < 1:
        raise ClientLimit("daily limit is 0")
    stmt = (insert(m.WebClientUsage).values(day=dk, client=client, used=1)
            .on_conflict_do_update(index_elements=[m.WebClientUsage.day, m.WebClientUsage.client],
                                   set_={"used": m.WebClientUsage.used + 1}, where=(m.WebClientUsage.used + 1 <= limit))
            .returning(m.WebClientUsage.used))
    with _own_session() as s:
        row = s.execute(stmt).first()
        s.commit()
    if row is None:
        raise ClientLimit(f"daily limit {limit} reached")
    return int(row[0])


def release_client(client: str, day: str | None = None) -> None:
    with _own_session() as s:
        s.execute(update(m.WebClientUsage).where(m.WebClientUsage.day == (day or day_key()),
                                                 m.WebClientUsage.client == client)
                  .values(used=m.WebClientUsage.used - 1))
        s.execute(update(m.WebClientUsage).where(m.WebClientUsage.used < 0).values(used=0))
        s.commit()


class RequestCredits:
    """Credits of ONE web answer: reserves per Tavily call (max `cap` per request) and counts what was reserved."""

    def __init__(self, monthly_limit: int, cap: int):
        self.monthly_limit, self.cap, self.spent = monthly_limit, cap, 0

    def reserve(self, n: int) -> None:
        if self.spent + n > self.cap:
            raise RequestCapReached(f"per-request cap {self.cap}")
        reserve_credits(n, self.monthly_limit)
        self.spent += n

    def release(self, n: int) -> None:
        n = min(n, self.spent)
        release_credits(n)
        self.spent -= n

    def extra(self, n: int) -> None:
        """The provider charged more than estimated: count it (never silent, may pass the limit by the difference)."""
        with _own_session() as s:
            s.execute(insert(m.WebCredit).values(month=month_key(), used=n)
                      .on_conflict_do_update(index_elements=[m.WebCredit.month], set_={"used": m.WebCredit.used + n}))
            s.commit()
        self.spent += n
