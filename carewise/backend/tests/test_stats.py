"""Usage totals count only real use, and /status says when people can't use the app."""
import httpx
import pytest

from app.core import uptime
from app.core.auth import create_access_token
from app.core.config import get_settings
from app.core.database import get_db
from app.main import app
from app.models.db import Conversation, Message, User
from app.services import demo, stats


@pytest.fixture
async def client(db, monkeypatch):
    async def session():
        yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, session)
    monkeypatch.setattr(uptime, "_ok_at", None)
    demo._recent_by_ip.clear()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        yield c


async def person(db, email, safety=False, sent=1, **fields):
    user = User(email=email, hashed_password="x", display_name="P", **fields)
    db.add(user)
    await db.flush()
    if sent:
        chat = Conversation(user_id=user.id)
        chat.messages = [Message(role="user", content="hi") for _ in range(sent)]
        chat.messages.append(Message(role="assistant", content="ok", agent_used="safety" if safety else "emotional_support"))
        db.add(chat)
    await db.commit()
    return user


def auth(user):
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def test_own_test_and_demo_accounts_are_not_counted_as_users(client, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "stats_owner_emails", "Owner@x.com")
    monkeypatch.setattr(get_settings(), "stats_exclude_emails", "tester@x.com, a@example.com")
    owner = await person(db, "owner@x.com", safety=True, email_verified=True)
    await person(db, "tester@x.com", safety=True)
    await person(db, "carer@x.com", safety=True, sent=3)
    await person(db, "quiet@x.com", sent=0)
    assert (await client.post("/api/auth/demo")).status_code == 201
    await stats.count(db, stats.DEMO_MESSAGE)
    await stats.count(db, stats.DEMO_MESSAGE)

    body = (await client.get("/api/stats", headers=auth(owner))).json()
    assert body["accounts"] == 2 and body["accounts_that_sent_a_message"] == 1 == body["active_last_7_days"]
    assert body["messages"] == 3 and body["safety_responses"] == 1
    # The demo's pre-filled chat isn't counted as something a visitor sent.
    assert body["demo"]["started"] == 1 and body["demo"]["messages"] == 2


async def test_only_the_verified_owner_can_see_the_numbers(client, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "stats_owner_emails", "owner@x.com")
    impostor = await person(db, "owner@x.com", email_verified=False)
    other = await person(db, "carer@x.com", email_verified=True)
    for user in (impostor, other):
        assert (await client.get("/api/stats", headers=auth(user))).status_code == 404
    assert (await client.get("/api/stats")).status_code in (401, 403)


async def test_status_is_down_when_the_database_is(client, monkeypatch):
    pings, broken = [], [False]

    async def ping():
        pings.append(1)
        if broken[0]:
            raise ConnectionError("suspended")

    monkeypatch.setattr(uptime, "_ping", ping)
    for _ in range(5):
        assert (await client.head("/status")).status_code == 200
    assert len(pings) == 1  # frequent monitoring must not keep the database awake

    broken[0] = True

    async def failing():
        raise ConnectionError("suspended")
        yield

    monkeypatch.setitem(app.dependency_overrides, get_db, failing)
    login = {"email": "a@example.com", "password": "whatever-1"}
    assert (await client.post("/api/auth/login", json=login)).status_code == 500
    assert (await client.get("/status")).status_code == 503  # noticed at once, not hours later
    assert (await client.get("/health")).status_code == 200  # the host mustn't restart the server for it
    broken[0] = False
    assert (await client.get("/status")).json() == {"status": "up"}
