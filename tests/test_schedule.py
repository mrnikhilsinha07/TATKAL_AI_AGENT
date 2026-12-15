import sqlite3
from datetime import timedelta
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.journey import now


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "planner.db"
    monkeypatch.setenv("TATKAL_DB", str(path))
    return path


@pytest.fixture
def client(db):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def trip():
    return dict(
        mock=True,
        source="NDLS",
        destination="Mumbai",
        train="99003",
        travel_class="3A",
        passengers=1,
        journey_date=str(now().date() + timedelta(days=5)),
        origin_date=None,
    )


def test_catalog(client):
    result = client.get("/api/catalog").json()
    assert result["mock"] and "NDLS" in result["stations"]["New Delhi"]
    assert len({t["number"] for t in result["trains"]}) == 42
    assert all("availability" not in t for t in result["trains"])


@pytest.mark.parametrize("code,hour", [("SL", 11), ("3A", 10)])
def test_overnight(client, trip, code, hour):
    trip["travel_class"] = code
    saved = client.post("/api/journey", json=trip).json()
    assert saved["origin_date"] == str(now().date() + timedelta(days=4))
    item = client.get("/api/journeys").json()[0]
    assert (
        item["journey"]["mock"]
        and item["opens"] == f"{now().date()+timedelta(days=3)}T{hour}:00:00+05:30"
    )


@pytest.mark.parametrize(
    "change",
    [dict(destination="Delhi"), dict(source="Jaipur"), dict(travel_class="1A")],
)
def test_invalid(client, trip, change):
    assert client.post("/api/journey", json=trip | change).status_code == 422


def test_history(client, trip, db):
    trip["train"] = "12345"
    trip.pop("mock")
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE preferences(id INTEGER PRIMARY KEY, data TEXT)")
        conn.execute("INSERT INTO preferences VALUES (1,?)", (json.dumps(trip),))
    assert client.get("/api/journey").json() == trip
    for _ in range(2):
        client.post("/api/journey", json=trip | {"train": "99002"})
    new, old = client.get("/api/journeys").json()
    assert old["journey"] == trip
    url = f"/api/journeys/{new['id']}"
    assert client.delete(url).status_code == 200
    assert client.delete(url).status_code == 404
    assert client.get("/api/journey").json() == trip


def test_manual_number(client, trip):
    trip.pop("mock")
    assert client.post("/api/journey", json=trip).json() == trip
    assert "mock" not in client.get("/api/journeys").json()[0]["journey"]


def test_resaving_keeps_passenger_link(client, trip):
    first = client.post("/api/journey", json=trip).json()
    original = client.get("/api/journeys").json()[0]
    client.post("/api/journey", json=trip | {"train": "99002"})
    client.post("/api/journey", json=first)
    assert client.get("/api/journeys").json()[0] == original
    assert client.get("/api/journey").json() == first
