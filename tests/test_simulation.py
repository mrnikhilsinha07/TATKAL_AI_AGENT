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


def test_model_dispatch_recovery(client, payload, monkeypatch):
    from app import agent
    import json

    names = ["plan_journey", "search_trains", "select_passengers", "reserve_simulated"]

    def fake(path, data=None):
        if path == "tags":
            return {"models": [{"name": "test:local"}]}
        assert "Test A" not in str(data)
        return {
            "message": {
                "content": json.dumps({"calls": [{"name": name} for name in names]})
            }
        }

    monkeypatch.setattr(agent, "ollama", fake)
    path = start(client, payload | {"scenario": "lost", "model": "test:local"})
    run = wait(client, "waiting")
    assert (
        run["model"] == "test:local" and run["recovered"] and run["number"] == "99002"
    )
    assert [step["name"] for step in run["tasks"]] == names + ["observe", "evaluate"]
    assert run["tasks"][-2]["status"] == "waiting"
    assert (
        client.post("/api/simulation/clear", json={"confirm": True}).status_code == 409
    )
    assert client.post(path + "/approve", json={"confirm": True}).status_code == 200
    done = wait(client)
    assert all(step["status"] == "done" for step in done["tasks"])
    assert client.get(URL).json()["analytics"]["credits"] == done["fare"]


def test_memory_reset(client, payload):
    path = start(client, payload | {"budget": 1400})
    report = wait(client, "waiting")
    assert report["number"] == "99003" and report["fare"] <= 1400
    client.post(path + "/approve", json={"confirm": True})
    trip = wait(client)["trip"]
    assert client.post("/api/journey", json=trip).status_code == 200
    assert client.post("/api/simulation/clear", json={}).status_code == 409
    assert (
        client.post("/api/simulation/clear", json={"confirm": True}).status_code == 200
    )
    assert client.get(URL).json()["analytics"]["total"] == 0
    assert client.get("/api/journeys").json() == []
    with storage.ledger() as db:
        for table in ("frames", "tickets", "simulations"):
            assert not db.execute("SELECT * FROM " + table).fetchall()


def test_recovery_stop(client, payload):
    path = start(client, payload | {"scenario": "lost"})
    report = wait(client, "waiting")
    assert report["recovered"]
    assert client.post(path + "/emergency", json={}).status_code == 200
    result = wait(client)
    assert result["tasks"][-2]["status"] == "stopped" and "pnr" not in result


@pytest.mark.parametrize(
    "message,reason",
    [
        ("Delhi to Mumbai tomorrow in 3A budget 99", "Minimum"),
        ("Delhi to Mumbai in 3A", "journey date"),
        ("Delhi to Mumbai tomorrow in SL or CC", "one travel class"),
    ],
)
def test_failure_reasons(client, payload, message, reason):
    start(client, payload | {"message": message, "budget": 99})
    run = wait(client)
    assert reason in run["reason"]
    assert any(step["status"] == "failed" for step in run["tasks"])
    assert run["frames"] == []


def test_shutdown_cancels_waiting_browser(tmp_path, monkeypatch, payload):
    monkeypatch.setenv("TATKAL_DB", str(tmp_path / "shutdown.db"))
    with TestClient(app) as session:
        start(session, dict(payload, model="rules"))
        wait(session, "waiting")
        worker = control.active.thread
    assert not worker.is_alive()
    assert control.active is None
