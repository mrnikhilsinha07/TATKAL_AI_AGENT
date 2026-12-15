"""Single-user SQLite ledger. Never persist raw prompts or vault records."""

import json
import os
import sqlite3
from contextlib import contextmanager, closing

from .domain import Failure


@contextmanager
def ledger():
    with closing(
        sqlite3.connect(os.getenv("TATKAL_DB", "journey.db"), timeout=3)
    ) as db, db:
        db.executescript("""
          CREATE TABLE IF NOT EXISTS simulations(id TEXT PRIMARY KEY, report TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS frames(run TEXT, stage TEXT, image BLOB, PRIMARY KEY(run,stage));
          CREATE TABLE IF NOT EXISTS tickets(
            route TEXT, day TEXT, passenger TEXT, train TEXT, cabin TEXT, run TEXT,
            PRIMARY KEY(route,day,passenger));
        """)
        yield db


def persist(db, report):
    db.execute(
        "INSERT INTO simulations VALUES (?,?) ON CONFLICT(id) DO UPDATE SET report=excluded.report",
        (report["id"], json.dumps(report)),
    )


def inventory(db, report):
    trip = report["trip"]
    route = trip["source"] + " → " + trip["destination"]
    day = trip["journey_date"]
    rows = db.execute(
        "SELECT passenger,train,cabin FROM tickets WHERE route=? AND day=?",
        (route, day),
    ).fetchall()
    occupied = {}
    for passenger, number, cabin in rows:
        if passenger in report.get("party", []):
            raise Failure(
                "Duplicate blocked. A test passenger already has this route and date."
            )
        if cabin == trip["travel_class"]:
            occupied[number] = occupied.get(number, 0) + 1
    return occupied


def issue(report, image):
    trip = report["trip"]
    with ledger() as db:
        db.execute("BEGIN IMMEDIATE")
        remaining = 4 - inventory(db, report).get(report["number"], 0)
        if remaining < len(report["party"]):
            raise Failure("Simulated seats changed before checkout.")
        db.executemany(
            "INSERT INTO tickets VALUES(?,?,?,?,?,?)",
            [
                (
                    trip["source"] + " → " + trip["destination"],
                    trip["journey_date"],
                    alias,
                    report["number"],
                    trip["travel_class"],
                    report["id"],
                )
                for alias in report["party"]
            ],
        )
        db.execute(
            "INSERT INTO frames VALUES(?,?,?)", (report["id"], "Confirmation", image)
        )
        persist(db, report)


def record(report, stage=None, image=None):
    with ledger() as db:
        if stage:
            db.execute(
                "INSERT OR REPLACE INTO frames VALUES(?,?,?)",
                (report["id"], stage, image),
            )
        persist(db, report)


def history():
    with ledger() as db:
        return [
            json.loads(row[0])
            for row in db.execute(
                "SELECT report FROM simulations ORDER BY rowid DESC LIMIT 50"
            )
        ]


def interrupt_stale():
    with ledger() as db:
        for (raw,) in db.execute(
            "SELECT report FROM simulations WHERE json_extract(report,'$.status') IN ('running','waiting','paying')"
        ).fetchall():
            report = json.loads(raw)
            for task in report.get("tasks", []):
                if task["status"] in ("running", "waiting"):
                    task["status"] = "failed"
                elif task["status"] == "pending":
                    task["status"] = "skipped"
            report.update(
                status="failed", reason="Local server restarted before completion."
            )
            persist(db, report)


def analytics():
    with ledger() as db:
        rows = db.execute(
            """SELECT json_extract(report,'$.status'),count(*),
          sum(coalesce(json_extract(report,'$.fare'),0)) FROM simulations GROUP BY 1"""
        ).fetchall()
    counts = {status: n for status, n, _ in rows}
    return dict(
        total=sum(counts.values()),
        confirmed=counts.get("confirmed", 0),
        failed=counts.get("failed", 0),
        stopped=counts.get("stopped", 0),
        credits=sum(value for status, _, value in rows if status == "confirmed"),
    )


def clear_memory():
    with ledger() as db:
        db.execute("BEGIN IMMEDIATE")
        for table in ("frames", "simulations", "tickets", "journeys", "preferences"):
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone():
                db.execute("DELETE FROM " + table)
