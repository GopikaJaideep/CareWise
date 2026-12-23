"""Reminders without keeping the database awake.

A job that queried every minute kept Neon's scale-to-zero database awake around the clock and used
up the month's free compute, which took the whole app down; an hourly check still used most of it.
These tests pin the replacement: no polling at all, only exact timers set without a query.
"""
from datetime import datetime, timedelta, timezone

import pytest
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.db import CareTask
from app.services import scheduler


@pytest.fixture
async def running(db, monkeypatch):
    """A started scheduler whose jobs use the test database."""
    monkeypatch.setattr(scheduler, "SessionLocal", async_sessionmaker(db.bind, expire_on_commit=False))
    sent = []

    async def fake_push(_db, user_id, title, body, tag):
        sent.append((user_id, tag))

    monkeypatch.setattr(scheduler, "send_push_to_user", fake_push)
    scheduler.start_scheduler()
    yield sent
    scheduler.stop_scheduler()


def timer(task_id):
    return scheduler._scheduler.get_job(f"task_reminder_{task_id}")


async def add(db, **fields):
    task = CareTask(user_id=1, title=fields.pop("title", "Chemo"), **fields)
    db.add(task)
    await db.commit()
    return task


def test_nothing_polls_the_database(running):
    # Only one-off timers, and the once-a-day morning message. A repeating job (IntervalTrigger)
    # or a cron that fires more than daily would keep a scale-to-zero database awake.
    for job in scheduler._scheduler.get_jobs():
        trigger = job.trigger
        assert isinstance(trigger, (CronTrigger, DateTrigger)), job.id
        if isinstance(trigger, CronTrigger):
            fields = {f.name: str(f) for f in trigger.fields}
            assert fields["hour"] != "*" and fields["minute"] != "*", f"{job.id} fires more than daily"


async def test_startup_sets_a_timer_for_every_upcoming_reminder(db, running):
    now = datetime.now(timezone.utc)
    soon = await add(db, due_at=now + timedelta(minutes=30))
    later = await add(db, due_at=now + timedelta(hours=3))
    done = await add(db, due_at=now + timedelta(minutes=30), completed=True)
    reminded = await add(db, due_at=now + timedelta(minutes=30), reminded_at=now)
    await add(db, title="No due time")

    past = await add(db, due_at=now - timedelta(hours=1))
    assert await scheduler._plan_reminders() == 2
    run_at = timer(soon.id).next_run_time
    assert abs(run_at - (soon.due_at.replace(tzinfo=timezone.utc) - timedelta(minutes=5))) < timedelta(seconds=2)
    assert timer(later.id) is not None  # hours away: still planned now, since nothing re-checks later
    assert timer(done.id) is None and timer(reminded.id) is None and timer(past.id) is None


def test_a_new_task_gets_its_timer_without_a_query(running):
    now = datetime.now(timezone.utc)
    scheduler.note_task_due(41, now + timedelta(minutes=20))
    scheduler.note_task_due(42, now + timedelta(minutes=2))  # under 5 minutes away: remind now
    scheduler.note_task_due(43, now + timedelta(days=2))
    scheduler.note_task_due(44, None)
    scheduler.note_task_due(45, now - timedelta(minutes=1))  # already past
    assert timer(41) is not None and timer(43) is not None
    assert timer(42).next_run_time - now < timedelta(seconds=5)
    assert timer(44) is None and timer(45) is None


async def test_a_reminder_is_sent_once_and_skipped_if_the_task_changed(db, running):
    sent = running
    now = datetime.now(timezone.utc)
    due = await add(db, due_at=now + timedelta(minutes=4))
    await scheduler._send_task_reminder(due.id)
    await scheduler._send_task_reminder(due.id)  # a second timer must not send it twice
    assert sent == [(1, f"carewise-task-{due.id}")]

    done = await add(db, due_at=now + timedelta(minutes=4), completed=True)
    moved = await add(db, due_at=now + timedelta(hours=2))  # due time moved after the timer was set
    await scheduler._send_task_reminder(done.id)
    await scheduler._send_task_reminder(moved.id)
    await scheduler._send_task_reminder(999)  # deleted
    assert len(sent) == 1
    assert timer(moved.id) is not None  # its timer moved to the new time


async def test_demos_are_cleared_by_a_timer_at_expiry_not_by_polling(db, running):
    from app.models.db import User
    from app.services import demo

    created = datetime.now(timezone.utc)
    scheduler.note_demo_created(created)
    scheduler.note_demo_created(created + timedelta(minutes=2))  # same ten-minute slot: one timer
    purges = [j for j in scheduler._scheduler.get_jobs() if j.id.startswith("purge_demos_")]
    assert len(purges) == 1
    assert purges[0].next_run_time - created >= timedelta(hours=demo.DEMO_TTL_HOURS)

    # After a restart, the startup clean-up re-arms timers for demos still live.
    for job in purges:
        job.remove()
    db.add(User(email="d@demo.carewise.invalid", hashed_password="x", display_name="Sam", is_demo=True))
    await db.commit()
    await scheduler._purge_demos()
    assert any(j.id.startswith("purge_demos_") for j in scheduler._scheduler.get_jobs())
