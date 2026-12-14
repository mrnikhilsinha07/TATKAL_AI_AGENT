import json
import os
import sqlite3
from contextlib import closing
from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict

from app import agent
from app.journey import Journey, ClassCode, now, opening

router = APIRouter(prefix="/api")


def preferences(value=None):
    with closing(sqlite3.connect(os.getenv("TATKAL_DB", "journey.db"))) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS preferences (id INTEGER PRIMARY KEY, data TEXT)"
        )
        if value:
            db.execute(
                "INSERT OR REPLACE INTO preferences VALUES (1, ?)",
                (value.model_dump_json(),),
            )
        row = db.execute("SELECT data FROM preferences WHERE id=1").fetchone()
        if row:

            return json.loads(row[0])


@router.get("/journey")
def load():
    return preferences()


@router.post("/journey")
def save(journey: Journey):
    return preferences(journey)


@router.get("/status")
def status():
    return {"connected": agent.connected(), "now": now()}


@router.get("/countdown")
def countdown(start: date, travel_class: ClassCode):
    if start.year < 1900:
        raise HTTPException(422, "Invalid start date")
    return {"opens": opening(start, travel_class), "now": now()}


class Request(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=500)


@router.post("/chat")
def chat(request: Request):
    try:
        fields, mode = agent.extract(request.message)
    except ValueError:
        raise HTTPException(422, "Check the date and passenger count (1–4).")
    return {"fields": fields, "mode": mode}
