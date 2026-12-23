"""Usage numbers that can be quoted honestly.

Counts only: never message text, names or anything about a person. The owner's own accounts are
left out, and demo visits are reported apart from real accounts. Demo accounts are deleted after a
day, so their activity is kept as daily totals (UsageCounter), from the day that was added on.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentName
from app.core.config import get_settings
from app.models.db import Conversation, Message, UsageCounter, User

DEMO_STARTED = "demo_started"
DEMO_MESSAGE = "demo_message"
DEMO_SAFETY = "demo_safety_response"


async def count(db: AsyncSession, name: str, now: datetime | None = None) -> None:
    """Add one to today's total. The caller commits."""
    day = (now or datetime.now(timezone.utc)).date().isoformat()
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    await db.execute(
        insert(UsageCounter).values(day=day, name=name, count=1).on_conflict_do_update(
            index_elements=["day", "name"], set_={"count": UsageCounter.count + 1},
        )
    )


def is_owner(user: User) -> bool:
    """Verified only: otherwise anyone could register the owner's address and read the numbers."""
    return user.email_verified and user.email.lower() in get_settings().stats_owner_emails_list


async def usage(db: AsyncSession, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    settings = get_settings()
    left_out = settings.stats_owner_emails_list + settings.stats_exclude_emails_list
    real = [User.is_demo.is_(False), func.lower(User.email).not_in(left_out)]

    def messages(what, *where):
        return select(what).select_from(Message).join(Conversation).join(User).where(*real, *where)

    sent = Message.role == "user"
    totals = dict((await db.execute(
        select(UsageCounter.name, func.sum(UsageCounter.count)).group_by(UsageCounter.name)
    )).all())
    people = func.count(func.distinct(User.id))
    return {
        "accounts": await db.scalar(select(func.count()).select_from(User).where(*real)),
        "accounts_that_sent_a_message": await db.scalar(messages(people, sent)),
        "active_last_7_days": await db.scalar(messages(people, sent, Message.created_at >= now - timedelta(days=7))),
        "messages": await db.scalar(messages(func.count(Message.id), sent)),
        "safety_responses": await db.scalar(
            messages(func.count(Message.id), Message.agent_used == AgentName.SAFETY.value)
        ),
        "demo": {
            "started": totals.get(DEMO_STARTED, 0),
            "messages": totals.get(DEMO_MESSAGE, 0),
            "safety_responses": totals.get(DEMO_SAFETY, 0),
            "counted_since": await db.scalar(select(func.min(UsageCounter.day))),
        },
    }
