import json
from contextlib import contextmanager
from app.db import connection
from app.records import Records
from datetime import date

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, Field, ConfigDict

from app import agent
from app.catalog import STATIONS, TRAINS
from app.journey import Journey, ClassCode, now, opening

router = APIRouter(prefix="/api")


@contextmanager
def database():
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            """CREATE TABLE IF NOT EXISTS journeys (
            id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT UNIQUE, recency INTEGER DEFAULT 0)"""
        )
        db.execute("CREATE INDEX IF NOT EXISTS recent ON journeys(recency DESC)")
        # Import the Phase 2 preference in the same transaction.
        db.execute(
            "CREATE TABLE IF NOT EXISTS preferences (id INTEGER PRIMARY KEY, data TEXT)"
        )
        records = Records(db)
        legacy = db.execute("SELECT data FROM preferences WHERE id=1").fetchone()
        if legacy:
            db.execute(
                "INSERT OR IGNORE INTO journeys(data) VALUES (?)",
                (records.seal(legacy[0]),),
            )
            db.execute("DELETE FROM preferences WHERE id=1")
        yield db, records


@router.get("/catalog")
def catalog():
    return {"mock": True, "stations": STATIONS, "trains": list(TRAINS.values())}


@router.get("/journey")
def load():
    with database() as (db, records):
        row = db.execute(
            "SELECT data FROM journeys ORDER BY recency DESC LIMIT 1"
        ).fetchone()
        return json.loads(records.read(row[0])) if row else None


@router.post("/journey")
def save(journey: Journey):
    with database() as (db, records):
        db.execute(
            """INSERT INTO journeys(data, recency)
            VALUES (?, (SELECT COALESCE(MAX(recency),0)+1 FROM journeys))
            ON CONFLICT(data) DO UPDATE SET recency=excluded.recency""",
            (records.seal(journey.model_dump_json()),),
        )
    return journey


@router.get("/journeys")
def schedule():
    with database() as (db, records):
        rows = db.execute(
            "SELECT id,data FROM journeys ORDER BY recency DESC"
        ).fetchall()
    items = []
    for key, raw in rows:
        data = json.loads(records.read(raw))
        start = date.fromisoformat(data.get("origin_date") or data["journey_date"])
        items.append(
            dict(id=key, journey=data, opens=opening(start, data["travel_class"]))
        )
    return items


@router.delete("/journeys/{key}")
def remove(key: int = Path(ge=1, le=2**63 - 1)):
    with database() as (db, records):
        if not db.execute("DELETE FROM journeys WHERE id=?", (key,)).rowcount:
            raise HTTPException(404, "Journey already removed")
    return {"removed": key}


@router.get("/models")
def models():
    return {"default": agent.MODEL, "models": agent.models()}


@router.get("/status")
def status():
    installed = agent.models()
    with database() as (db, records):
        db.execute("SELECT 1").fetchone()
    return {
        "connected": agent.MODEL in installed,
        "database": True,
        "default": agent.MODEL,
        "models": installed,
        "now": now(),
    }


@router.get("/countdown")
def countdown(start: date, travel_class: ClassCode):
    if start.year < 1900:
        raise HTTPException(422, "Invalid start date")
    return {"opens": opening(start, travel_class), "now": now()}


class Request(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    model: agent.ModelName | None = None
    context: agent.Context = Field(default_factory=agent.Context)
    message: str = Field(min_length=1, max_length=500)


@router.post("/chat")
def chat(request: Request):
    if agent.sensitive(request.message):
        raise HTTPException(422, "Use journey details only. Never enter credentials.")
    try:
        return agent.converse(request.message, request.model, request.context)
    except agent.Clarify as error:
        raise HTTPException(422, str(error))
    except ValueError:
        raise HTTPException(422, "Check the date and passenger count (1–4).")
