"""Checks against in-process fixtures and temporary databases only."""

import os
import sqlite3
from datetime import timedelta
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from starlette.datastructures import Headers

import start_local
from app import agent
from app.journey import now
from app.main import app
from app.security import local, MAX_BODY
from app.simulation import storage


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "private.db"
    monkeypatch.setenv("TATKAL_DB", str(path))
    return path


@pytest.fixture
def client(db):
    with TestClient(app) as session:
        yield session


@pytest.mark.parametrize(
    "peer,host,expected",
    [
        ("127.0.0.1", "localhost:3000", True),
        ("::1", "[::1]:3000", True),
        ("127.0.0.1", "untrusted.invalid", False),
        ("192.0.2.1", "localhost", False),
    ],
)
def test_loopback_policy(peer, host, expected):
    assert local({"client": (peer, 123)}, Headers({"host": host})) == expected


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://example.invalid"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Host": "invalid.example"},
    ],
)
def test_reject_untrusted_origin(client, headers):
    assert client.get("/api/journeys", headers=headers).status_code == 403
    assert (
        client.post("/api/simulation/runs", json={}, headers=headers).status_code == 403
    )


def test_security_headers(client):
    response = client.get("/")
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/journey").headers["cache-control"] == "no-store"


def test_body_checks(client):
    assert client.post("/api/chat", data={"message": "test"}).status_code == 415
    assert client.post("/api/chat", json={"message": "x" * MAX_BODY}).status_code == 413
    assert client.delete("/api/journeys/" + str(2**64)).status_code == 422


def test_invalid_values_private(client, caplog):
    marker = "private-sample"
    response = client.post("/api/journey", json={"source": "<" + marker + ">"})
    assert response.status_code == 422
    assert marker not in response.text + caplog.text
    assert client.get("/api/journeys").json() == []


def test_no_sensitive_chat_forwarded(client, monkeypatch):
    call = Mock()
    monkeypatch.setattr(agent, "ollama", call)
    assert (
        client.post("/api/chat", json={"message": "password example"}).status_code
        == 422
    )
    call.assert_not_called()


def test_ledger_after_restart(db):
    trip = dict(
        source="O'Brien",
        destination="Delhi",
        journey_date=str(now().date() + timedelta(days=2)),
        travel_class="SL",
    )
    with TestClient(app) as client:
        assert client.post("/api/journey", json=trip).status_code == 200
        storage.record({"id": "completed", "status": "confirmed", "fare": 120})
        storage.record({"id": "incomplete", "status": "waiting"})
    with TestClient(app) as client:
        assert client.get("/api/journey").json()["source"] == "O'Brien"
        data = client.get("/api/simulation/runs").json()
        assert data["analytics"]["credits"] == 120
        assert data["runs"][0]["status"] == "failed"
    if os.name == "posix":
        assert db.stat().st_mode & 0o077 == 0


def test_no_unneeded_read(client, monkeypatch):
    url = "/api/simulation/runs"
    tag = client.get(url).headers["etag"]
    headers = {"If-None-Match": tag}
    with monkeypatch.context() as m:
        m.setattr(storage, "history", Mock(side_effect=AssertionError))
        assert client.get(url, headers=headers).status_code == 304
    storage.record({"id": "updated", "status": "failed"})
    changed = client.get(url, headers=headers)
    assert changed.status_code == 200 and changed.headers["etag"] != tag
    client.post("/api/simulation/clear", json={"confirm": True})
    assert (
        client.get(url, headers={"If-None-Match": changed.headers["etag"]}).json()[
            "runs"
        ]
        == []
    )


@pytest.mark.parametrize("error", [TimeoutError, ConnectionResetError, RecursionError])
def test_model_transport(client, monkeypatch, error):
    call = Mock(side_effect=error)
    monkeypatch.setattr(agent, "ollama", call)
    response = client.get("/api/status").json()
    assert response["models"] == [] and not response["connected"]
    call.assert_called_once_with("tags")
    assert (
        client.post("/api/chat", json={"message": "Delhi to Mumbai tomorrow"}).json()[
            "mode"
        ]
        == "Local rules"
    )


def test_database_error(client, monkeypatch):
    monkeypatch.setattr(
        sqlite3, "connect", Mock(side_effect=sqlite3.OperationalError("private-path"))
    )
    response = client.get("/api/journey")
    assert response.status_code == 503 and "private-path" not in response.text


@pytest.mark.parametrize("ready", [True, False])
def test_installer(monkeypatch, ready):
    monkeypatch.setattr(
        start_local, "dependencies_ready", Mock(side_effect=[ready, True])
    )
    install = Mock()
    monkeypatch.setattr(start_local.subprocess, "check_call", install)
    start_local.ensure_dependencies()
    assert install.call_count == int(not ready)


def test_missing_package(monkeypatch):
    monkeypatch.setattr(
        start_local.metadata,
        "version",
        Mock(side_effect=start_local.metadata.PackageNotFoundError),
    )
    assert not start_local.dependencies_ready()
