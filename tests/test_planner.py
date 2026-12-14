from datetime import timedelta, date

import pytest
from fastapi.testclient import TestClient

from app import agent
from app.main import app
from app.journey import now


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TATKAL_DB", str(tmp_path / "test.db"))
    with TestClient(app) as c:
        yield c


@pytest.fixture
def trip():
    return dict(
        source="New Delhi",
        destination="Mumbai Central",
        travel_class="3A",
        journey_date=str(now().date() + timedelta(days=3)),
        train="12952",
        passengers=2,
    )


def test_save(client, trip):
    assert client.get("/api/journey").json() is None
    for count in (2, 4):
        trip["passengers"] = count
        result = client.post("/api/journey", json=trip)
        assert result.json() == trip | {"origin_date": None}
        assert client.get("/api/journey").json() == result.json()


@pytest.mark.parametrize(
    "change",
    [
        dict(source=" "),
        dict(source="mumbai CENTRAL"),
        dict(train="123"),
        dict(passengers=5),
        dict(passengers=0),
        dict(travel_class="XX"),
        dict(journey_date="2000-01-01"),
        dict(origin_date="2100-01-01"),
    ],
)
def test_invalid(client, trip, change):
    assert client.post("/api/journey", json=trip | change).status_code == 422
    assert client.get("/api/journey").json() is None


@pytest.mark.parametrize(
    "code,hour", [("3A", 10), ("2A", 10), ("SL", 11), ("CC", 10), ("1A", None)]
)
def test_countdown(client, code, hour):
    result = client.get(f"/api/countdown?start=2030-01-01&travel_class={code}").json()
    expected = f"2029-12-31T{hour}:00:00+05:30" if hour else None
    assert result["opens"] == expected


def test_offline(client, monkeypatch):
    def offline(*args):
        raise ConnectionRefusedError

    monkeypatch.setattr(agent, "ollama", offline)
    assert not client.get("/api/status").json()["connected"]
    result = client.post(
        "/api/chat",
        json={
            "message": "Take me from New Delhi to Mumbai Central tomorrow in 3AC for 2 passengers"
        },
    ).json()
    assert result["fields"] == dict(
        source="New Delhi",
        destination="Mumbai Central",
        journey_date=str(now().date() + timedelta(days=1)),
        travel_class="3A",
        passengers=2,
    )
    assert result["mode"] == "Local rules"


@pytest.mark.parametrize(
    "content,mode", [('{"source":"Patna"}', "Ollama"), ("bad", "Local rules")]
)
def test_model(client, monkeypatch, content, mode):
    def fake(path, payload=None):
        if path == "tags":
            return {"models": [{"name": agent.MODEL}]}
        assert payload["messages"][-1]["content"] == "Start at Patna"
        return {"message": {"content": content}}

    monkeypatch.setattr(agent, "ollama", fake)
    result = client.post("/api/chat", json={"message": "Start at Patna"}).json()
    assert result["mode"] == mode
    if mode == "Ollama":
        assert result["fields"]["source"] == "Patna"


def test_calendar():
    assert agent.rules(
        "Patna to Jaipur on 5 Jan in sleeper", date(2028, 12, 1)
    ) == dict(
        source="Patna",
        destination="Jaipur",
        journey_date=date(2029, 1, 5),
        travel_class="SL",
    )


def test_dashboard(client):
    assert "Tatkal" in client.get("/").text
    for path in ["app.js", "style.css", "rail.svg"]:
        assert client.get("/" + path).status_code == 200


@pytest.mark.parametrize(
    "sentence,expected",
    [
        (
            "Book a train from Pune to Goa on 2029-04-17 in 2AC",
            dict(
                source="Pune",
                destination="Goa",
                journey_date=date(2029, 4, 17),
                travel_class="2A",
            ),
        ),
        (
            "NDLS to BCT on Friday in CC",
            dict(
                source="NDLS",
                destination="BCT",
                journey_date=date(2029, 1, 5),
                travel_class="CC",
            ),
        ),
        (
            "Patna to Delhi day after tomorrow for two passengers",
            dict(
                source="Patna",
                destination="Delhi",
                journey_date=date(2029, 1, 3),
                passengers=2,
            ),
        ),
    ],
)
def test_requests(sentence, expected):
    assert agent.rules(sentence, date(2029, 1, 1)) == expected


@pytest.mark.parametrize(
    "message", [" ", "Delhi to Jaipur on 31 February", "5 passengers"]
)
def test_bad_chat(client, message):
    assert client.post("/api/chat", json={"message": message}).status_code == 422
