import asyncio
import time
from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.journey import now
from app.simulation import browser, control, storage
from app.simulation.domain import Instruction, Failure, plan, candidates

URL = "/api/simulation/runs"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TATKAL_DB", str(tmp_path / "test.db"))
    monkeypatch.setattr("app.agent.connected", lambda: False)
    with TestClient(app) as session:
        yield session


@pytest.fixture
def payload():
    return dict(
        message="Book from Delhi to Mumbai tomorrow in 3A for two passengers",
        profiles=[
            dict(alias=f"Test {x}", age=25, gender="Female", berth="Lower")
            for x in "AB"
        ],
    )


def start(client, payload):
    response = client.post(URL, json=payload)
    assert response.status_code == 202, response.text
    return URL + "/" + response.json()["id"]


def wait(client, status=None):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        state = client.get(URL).json()
        report = state["runs"][0]
        if not state["active"] or (status and report["status"] == status):
            if status:
                assert report["status"] == status, report
            return report
        time.sleep(0.08)
    pytest.fail(str(state))


@pytest.mark.parametrize(
    "change",
    [
        {"age": 0},
        {"age": 121},
        {"age": True},
        {"gender": "other"},
        {"berth": "invalid"},
        {"alias": "Real Name"},
        {"payment": "anything"},
    ],
)
def test_reject_profile(client, payload, change):
    payload["profiles"][0].update(change)
    assert client.post(URL, json=payload).status_code == 422


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Delhi to Delhi tomorrow in 3A",
        "Delhi to Mumbai yesterday in 3A",
        "Delhi to Mumbai tomorrow in 1A",
        "Delhi to Mumbai tomorrow for five passengers in SL",
        "Delhi to Mumbai tomorrow in SL for 3 passengers",
        "Delhi to Mumbai 2020-01-01 in SL",
        "https://example.com",
    ],
)
def test_invalid_instruction(client, payload, text):
    payload["message"] = text
    if not text:
        assert client.post(URL, json=payload).status_code == 422
        return
    start(client, payload)
    assert wait(client)["status"] == "failed"


def test_boundary(client, payload):
    assert (
        client.post(URL, json=payload | {"url": "https://example.com"}).status_code
        == 422
    )
    payload["profiles"][1] = payload["profiles"][0]
    assert client.post(URL, json=payload).status_code == 422
    assert client.get("/api/simulation/frames/missing/Search").status_code == 404


def test_rank(client, payload):
    payload["message"] += " prefer evening"
    trip, preference, _ = plan(Instruction(**payload))
    assert trip.journey_date == now().date() + timedelta(days=1)
    assert preference == "evening"
    rows = candidates(trip, preference, "normal", {"99002": 3})
    assert rows[0]["number"] == "99002" and rows[0]["seats"] == 1
    trip.train = "99003"
    assert candidates(trip, preference, "normal", {})[0]["number"] == "99003"
    trip.train = "12345"
    with pytest.raises(Failure):
        candidates(trip, preference, "normal", {})


def test_payment_gate_and_duplicate(client, payload):
    path = start(client, payload | {"scenario": "alternate"})
    assert client.post(path + "/approve", json={"confirm": True}).status_code == 409
    assert client.post(URL, json=payload).status_code == 409
    report = wait(client, "waiting")
    assert report["number"] == "99002" and report["party"] == ["Test A", "Test B"]
    assert any("Skip" in e["text"] for e in report["events"] if e["decision"])
    assert "pnr" not in report
    assert client.post(path + "/approve", json={}).status_code == 409
    assert (
        client.post(
            path + "/approve", json={"confirm": True, "card": "forbidden"}
        ).status_code
        == 422
    )
    assert client.post(path + "/approve", json={"confirm": True}).status_code == 200
    assert client.post(path + "/approve", json={"confirm": True}).status_code == 409
    result = wait(client)
    assert result["status"] == "confirmed" and result["pnr"].startswith("SIM-")
    assert len(result["frames"]) == 5
    for stage in result["frames"]:
        shot = client.get(f"/api/simulation/frames/{result['id']}/{stage}")
        assert shot.content.startswith(b"\xff\xd8")
    start(client, payload)
    assert "Duplicate" in wait(client)["reason"]
    with storage.ledger() as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 2


@pytest.mark.parametrize("scenario", ["full", "decline"])
def test_no_ticket(client, payload, scenario):
    path = start(client, payload | {"scenario": scenario})
    if scenario == "decline":
        wait(client, "waiting")
        client.post(path + "/approve", json={"confirm": True})
    result = wait(client)
    assert result["status"] == "failed" and "pnr" not in result
    assert ("declined" if scenario == "decline" else "enough") in result["reason"]
    with storage.ledger() as db:
        assert not db.execute("SELECT * FROM tickets").fetchall()


@pytest.mark.parametrize("command", ["stop", "emergency"])
def test_cancel(client, payload, command):
    path = start(client, payload)
    wait(client, "waiting")
    assert client.post(path + "/" + command, json={}).status_code == 200
    assert client.post(path + "/approve", json={"confirm": True}).status_code == 409
    assert wait(client)["status"] == "stopped"


def test_timeout(client, payload, monkeypatch):
    monkeypatch.setattr(control, "APPROVAL_SECONDS", 0.15)
    start(client, payload)
    assert wait(client)["reason"] == "Approval expired."


def test_retry_limit(client, payload, monkeypatch):
    fake = AsyncMock(side_effect=browser.BrowserTimeout("test"))
    monkeypatch.setattr(browser, "search", fake)
    start(client, payload)
    result = wait(client)
    assert result["status"] == "failed" and fake.await_count == 2
    assert any("Retrying" in e["text"] for e in result["events"])


def test_network_guard():
    for url, kind, method in [
        (browser.SITE, "fetch", "GET"),
        ("https://example.com/", "document", "GET"),
        (browser.SITE, "document", "POST"),
    ]:
        route = AsyncMock()
        route.request.url = url
        route.request.resource_type = kind
        route.request.method = method
        asyncio.run(browser.sandbox(route))
        route.abort.assert_awaited_once()
        route.fulfill.assert_not_called()


def test_interrupted(client):
    storage.record({"id": "previous", "status": "waiting"})
    storage.interrupt_stale()
    assert storage.history()[0]["status"] == "failed"


@pytest.mark.parametrize(
    "message",
    [
        "Book a ticket from Unknown to Mumbai tomorrow in SL",
        "Delhi to Mumbai tomorrow in SL for -1 passengers",
        "Delhi to Mumbai tomorrow in SL for 1.5 passengers",
        "Delhi to Mumbai tomorrow in SL for 5 travellers",
    ],
)
def test_strict_plan(client, payload, message):
    with pytest.raises(Failure):
        plan(Instruction(**(payload | {"message": message})))


def test_atomic_duplicate_protection(client, payload):
    trip, _, _ = plan(Instruction(**payload))
    report = dict(
        id="one",
        trip=trip.model_dump(mode="json"),
        number="99002",
        party=["Test A"],
        status="confirmed",
    )
    storage.issue(report, b"demo")
    with pytest.raises(Failure, match="Duplicate"):
        storage.issue(
            report | {"id": "two", "number": "99003", "party": ["Test B", "Test A"]},
            b"demo",
        )
    with storage.ledger() as db:
        assert db.execute("SELECT passenger FROM tickets").fetchall() == [("Test A",)]
        assert db.execute("SELECT run FROM frames").fetchall() == [("one",)]


def test_early_emergency(client, payload, monkeypatch):
    async def slow_browser(run, options):
        await asyncio.sleep(15)

    monkeypatch.setattr(control, "workflow", slow_browser)
    path = start(client, payload)
    assert client.post(path + "/emergency", json={}).status_code == 200
    assert wait(client)["reason"] == "Emergency stop"
