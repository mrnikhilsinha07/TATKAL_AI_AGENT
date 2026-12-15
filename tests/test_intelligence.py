import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from app import agent
from app.journey import Journey, now
from app.main import app
from app.simulation.domain import candidates


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TATKAL_DB", str(tmp_path / "test.db"))
    with TestClient(app) as c:
        yield c


def chat(client, message, context=None):
    return client.post(
        "/api/chat", json=dict(message=message, model="rules", context=context or {})
    )


def test_follow_up(client):
    a = chat(client, "Delhi to Mumbai").json()
    assert a["missing"] == ["journey_date", "travel_class"]
    b = chat(client, "tomorrow evening for two in 3A budget 1800", a["context"]).json()
    assert not b["missing"]
    c = chat(client, "change destination to Jaipur", b["context"]).json()["context"]
    assert c == dict(
        source="Delhi",
        destination="Jaipur",
        travel_class="3A",
        preference="evening",
        budget=1800,
        passengers=2,
        journey_date=str(now().date() + timedelta(days=1)),
    )
    assert chat(client, "change to sleeper", c).json()["fields"] == {
        "travel_class": "SL"
    }
    assert chat(client, "budget 1100").json()["missing"]


@pytest.mark.parametrize(
    "message",
    [
        "morning or evening",
        "SL or 3A",
        "today or tomorrow",
        "Friday or Saturday",
        "budget 2000 and budget 1400",
        "budget -300",
        "2 passengers and 3 passengers",
        "train 99001 or 99003",
        "Delhi to NDLS",
    ],
)
def test_ambiguous(client, message):
    assert chat(client, message).status_code == 422


@pytest.mark.parametrize(
    "content",
    [
        "bad",
        "{}",
        '{"passengers":true}',
        '{"travel_class":"EC"}',
        '{"source":"<script>"}',
        '{"approval":true}',
        '{"calls":[{"name":"open_url"}]}',
        '{"calls":[{"name":"reserve_simulated"},{"name":"select_passengers"},{"name":"search_trains"},{"name":"plan_journey"}]}',
        '{"calls":[{"name":"plan_journey"},{"name":"search_trains"},{"name":"search_trains"},{"name":"reserve_simulated"}]}',
    ],
)
def test_invalid_json_fallback(monkeypatch, content):
    monkeypatch.setattr(agent, "connected", lambda: True)
    monkeypatch.setattr(
        agent, "ollama", lambda *args: {"message": {"content": content}}
    )
    fields, mode, calls = agent.interpret("Patna to Delhi tomorrow in 3A")
    assert fields["source"] == "Patna" and calls == agent.TOOLS
    assert mode == "Local rules"


@pytest.mark.parametrize("error", [TimeoutError, ConnectionRefusedError])
def test_lost_connection(client, monkeypatch, error):
    def fail(path, payload=None):
        if path == "tags":
            return {"models": [{"name": "test:1"}]}
        raise error()

    monkeypatch.setattr(agent, "ollama", fail)
    result = client.post(
        "/api/chat", json={"message": "Delhi to Jaipur in CC", "model": "test:1"}
    ).json()
    assert result["mode"] == "Local rules" and result["fields"]["travel_class"] == "CC"


def test_selected_model(client, monkeypatch):
    def fake(path, payload=None):
        if path == "tags":
            return {
                "models": [
                    {"name": "test:1"},
                    {"name": "remote-cloud"},
                    {"name": "other:2"},
                ]
            }
        assert (
            payload["model"] == "other:2" and "calls" in payload["format"]["properties"]
        )
        assert "Patna" in payload["messages"][0]["content"]
        return {
            "message": {
                "content": json.dumps({"destination": "Delhi", "travel_class": "SL"})
            }
        }

    monkeypatch.setattr(agent, "ollama", fake)
    assert client.get("/api/models").json()["models"] == ["other:2", "test:1"]
    result = client.post(
        "/api/chat",
        json={
            "message": "head for the capital by sleeper",
            "model": "other:2",
            "context": {"source": "Patna"},
        },
    ).json()
    assert result["mode"] == "Ollama" and result["context"]["destination"] == "Delhi"
    assert (
        client.post(
            "/api/chat", json={"message": "x", "model": "https://example.com"}
        ).status_code
        == 422
    )


def test_score_budget_and_seat_weights():
    trip = Journey(
        source="New Delhi",
        destination="Mumbai Central",
        journey_date=now().date(),
        travel_class="3A",
        passengers=2,
    )
    fast = candidates(trip, "fast", "normal", {})
    cheap = candidates(trip, "cheap", "normal", {})
    assert fast[0]["number"] == "99001" and cheap[0]["number"] == "99003"
    assert all(
        sum(t["parts"].values()) == t["score"] <= 100 and t["reason"] for t in cheap
    )
    limited = candidates(trip, "fast", "normal", {}, 1400)
    assert [t["number"] for t in limited if t["eligible"]] == ["99003"]
    scarce = candidates(trip, "fast", "normal", {"99001": 3})
    row = next(t for t in scarce if t["number"] == "99001")
    assert row["score"] == fast[0]["score"] - 15 and not row["eligible"]
