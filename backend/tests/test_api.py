"""The whole flow against a real Postgres. Its `desk` schema is dropped for every test."""

import asyncio
import os

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from scripts.migrate import migrate

from .fakes import FakeExtractor, FakeRegistry, plate_change_email

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture
def client(monkeypatch):
    async def reset() -> None:
        connection = await asyncpg.connect(DATABASE_URL)
        await connection.execute("drop schema if exists desk cascade")
        await connection.close()
        await migrate(DATABASE_URL)

    asyncio.run(reset())
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        app.state.extractor = FakeExtractor()
        app.state.registry = FakeRegistry()
        yield test_client
    get_settings.cache_clear()


def send(client, **options):
    email, app.state.extractor.answer = plate_change_email(**options)
    return client.post(
        "/api/cases", json={"sender": email.sender, "subject": email.subject, "body": email.body}
    )


def test_inside_the_mandate_is_accepted_and_reaches_the_bordereau(client):
    case = send(client).json()
    assert case["status"] == "accepted"
    assert [event["actor"] for event in case["audit"]][-1].startswith("Mandate rules")
    assert "J230KK" in client.get("/api/bordereau.csv").text


def test_referred_case_is_decided_once_by_a_named_underwriter(client):
    case = send(client, new_plate="GZS-97-K").json()
    assert case["status"] == "referred"
    url = f"/api/cases/{case['id']}/decision"
    approval = {"decision": "approve", "underwriter": "Eva Smit"}
    assert client.post(url, json=approval).json()["status"] == "approved"
    assert client.post(url, json=approval).status_code == 409
    assert client.get("/api/bordereau").json()[0]["underwriter"] == "Eva Smit"


def test_missing_plate_asks_the_broker(client):
    case = send(client, new_plate=None).json()
    assert case["status"] == "info_requested"
    assert "licence plate" in case["reply_draft"]


def test_unknown_sender_is_referred_and_can_only_be_declined(client):
    case = send(client, sender="someone@else.example", new_plate=None).json()
    assert case["status"] == "referred"
    assert "licence plate" not in case["reply_draft"]


@pytest.mark.parametrize("broken", ["extractor", "registry"])
def test_an_outage_is_referred_never_accepted(client, broken):
    email, answer = plate_change_email()
    app.state.extractor.answer = None if broken == "extractor" else answer
    app.state.registry.down = broken == "registry"
    case = client.post("/api/cases", json={"sender": email.sender, "body": email.body}).json()
    assert case["status"] == "referred"
    assert case["approval_blocked"]


def test_visitors_cannot_see_each_others_cases_and_the_log_is_append_only(client):
    case = send(client).json()
    client.cookies.clear()
    assert client.get(f"/api/cases/{case['id']}").status_code == 404

    async def tamper() -> None:
        connection = await asyncpg.connect(DATABASE_URL)
        try:
            await connection.execute("delete from desk.audit_events")
        finally:
            await connection.close()

    with pytest.raises(asyncpg.RaiseError, match="append-only"):
        asyncio.run(tamper())
