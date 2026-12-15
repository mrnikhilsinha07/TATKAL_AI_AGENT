"""Release checks run only against disposable records and launch signals."""

import json
import os
import sqlite3
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.journey import now
import start_local


@pytest.fixture
def files():
    database = Path(os.environ["TATKAL_DB"])
    return database, Path(str(database) + ".key")


@pytest.fixture
def trip():
    return dict(
        source="Jaipur",
        destination="Delhi",
        journey_date=str(now().date() + timedelta(days=1)),
        travel_class="SL",
    )


def test_legacy_ciphertext_and_identity(files, trip):
    db, key = files
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE journeys(id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT UNIQUE, recency INTEGER DEFAULT 0)"
        )
        conn.execute("INSERT INTO journeys VALUES(22,?,4)", (json.dumps(trip),))
    with TestClient(app) as client:
        assert client.get("/api/status").json()["database"]
        assert client.get("/api/journeys").json()[0]["id"] == 22
        assert client.get("/api/journey").json() == trip
    with sqlite3.connect(db) as conn:
        data = conn.execute("SELECT data FROM journeys").fetchone()[0]
        assert isinstance(data, bytes) and b"Jaipur" not in data
    if os.name == "posix":
        assert key.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize("damage", ["missing", "wrong", "tampered"])
def test_no_silent_replacement(files, trip, damage):
    db, key = files
    with TestClient(app) as client:
        assert client.post("/api/journey", json=trip).is_success
        original = key.read_bytes()
        if damage == "missing":
            key.unlink()
        elif damage == "wrong":
            key.write_bytes(os.urandom(64))
        else:
            with sqlite3.connect(db) as conn:
                conn.execute("UPDATE journeys SET data=?", (b"damaged",))
        response = client.get("/api/journey")
        assert response.status_code == 503 and "Jaipur" not in response.text
        if damage == "missing":
            assert not key.exists()
        if damage != "tampered":
            key.write_bytes(original)
            assert client.get("/api/journey").json()["source"] == "Jaipur"


def test_local_stop_token(tmp_path, monkeypatch):
    for name in ("RUN", "STOP"):
        monkeypatch.setattr(start_local, name, tmp_path / name)
    start_local.RUN.write_bytes(b"instance")
    start_local.STOP.write_bytes(b"stale")
    server = SimpleNamespace(should_exit=False)

    def request_stop(_):
        assert not server.should_exit
        start_local.STOP.write_bytes(start_local.RUN.read_bytes())

    monkeypatch.setattr(start_local.time, "sleep", request_stop)
    start_local.watch_stop(server, b"instance")
    assert server.should_exit


def test_open_after_ready(monkeypatch):
    reply = Mock()
    reply.read.return_value = b"<title>Tatkal AI Agent</title>"
    from unittest.mock import MagicMock

    response = MagicMock()
    response.__enter__.return_value = reply
    attempt = Mock(side_effect=[ConnectionRefusedError, response])
    launch = Mock()
    monkeypatch.setattr(start_local, "urlopen", attempt)
    monkeypatch.setattr(start_local.webbrowser, "open", launch)
    monkeypatch.setattr(start_local.time, "sleep", lambda _: None)
    start_local.open_dashboard()
    assert attempt.call_count == 2
    launch.assert_called_once_with("http://127.0.0.1:3000/")


def test_release_version():
    assert app.version == "1.0.0"
