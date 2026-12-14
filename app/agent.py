import json
import os
import re
from datetime import date, datetime, timedelta
from http.client import HTTPException
from urllib.request import Request, urlopen

from pydantic import BaseModel, ConfigDict, Field

from app.journey import ClassCode, now

MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
URL = "http://127.0.0.1:11434/api/"


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str | None = None
    destination: str | None = None
    journey_date: date | None = None
    travel_class: ClassCode | None = None
    passengers: int | None = Field(None, ge=1, le=4)
    train: str | None = Field(None, pattern=r"^[0-9]{5}$")


def ollama(path, payload=None):
    body = json.dumps(payload).encode() if payload else None
    request = Request(
        URL + path, data=body, headers={"Content-Type": "application/json"}
    )
    with urlopen(request, timeout=12 if body else 1) as response:
        return json.load(response)


def connected():
    try:
        return any(m["name"] == MODEL for m in ollama("tags")["models"])
    except (HTTPException, OSError, KeyError, TypeError, ValueError):
        return False


def parse_date(text, today):
    for token, days in [("day after tomorrow", 2), ("tomorrow", 1), ("today", 0)]:
        if token in text:
            return today + timedelta(days=days)
    for pattern, fmt in [
        (r"\d{4}-\d\d-\d\d", "%Y-%m-%d"),
        (r"\d{1,2}/\d{1,2}/\d{4}", "%d/%m/%Y"),
    ]:
        if match := re.search(pattern, text):
            return datetime.strptime(match[0], fmt).date()
    months = r"jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
    text = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text)
    text = re.sub(rf"\b((?:{months})[a-z]*) (\d{{1,2}})\b", r"\2 \1", text)
    if m := re.search(rf"\b(\d{{1,2}}) ({months})[a-z]*,?(?: (\d{{4}})\b)?", text):
        month = datetime.strptime(m[2], "%b").month
        day = int(m[1])
        year = (
            int(m[3])
            if m[3]
            else today.year + ((month, day) < (today.month, today.day))
        )
        return date(year, month, day)
    for i, name in enumerate(
        "monday tuesday wednesday thursday friday saturday sunday".split()
    ):
        if name in text:
            return today + timedelta(days=(i - today.weekday()) % 7 or 7)


def rules(text, today):
    text = " ".join(text.lower().split())
    data = {"journey_date": parse_date(text, today)}
    for pattern, code in [
        (r"sl|sleeper", "SL"),
        (r"cc|(?:ac )?chair car", "CC"),
        (r"3a|3 ?ac|third ac|ac 3 tier", "3A"),
        (r"2a|2 ?ac|second ac|ac 2 tier", "2A"),
        (r"1a|1 ?ac|first ac", "1A"),
    ]:
        if re.search(rf"\b({pattern})\b", text):
            data["travel_class"] = code
            text = re.sub(rf"\b({pattern})\b", " ", text)
    if m := re.search(r"\b(\d{5})\b", text):
        data["train"] = m[1]
    if m := re.search(
        r"\b(\d+|one|two|three|four) (?:passenger|people|adult|ticket|seat)", text
    ):
        data["passengers"] = (
            int(m[1])
            if m[1].isdigit()
            else "zero one two three four".split().index(m[1])
        )
    text = re.sub(r"\b(?:in|by|on) +(?=to )", "", text)
    route = re.split(r"\bfrom ", text)[-1]
    route = re.sub(
        r"^.*?\b(?:train|travel|book|trip|tickets?|go|want|need) +", "", route
    )
    route = re.sub(r"^(?:a |me |a train |a ticket )+", "", route)
    route = re.sub(r"\b(?:in|by) +to ", "to ", route)
    if " to " in route:
        left, right = route.split(" to ", 1)
        right = re.split(
            r"[,?!\d]|\s+(?:on|for|in|by|with|train|tomorrow|today|day|next|this|please|monday|tuesday|wednesday|thursday|friday|saturday|sunday|jan\w*|feb\w*|mar\w*|apr\w*|may|jun\w*|jul\w*|aug\w*|sep\w*|oct\w*|nov\w*|dec\w*)\b",
            right.strip(),
        )[0]
        for key, value in zip(("source", "destination"), (left, right)):
            value = value.strip(" ,.")
            if value:
                data[key] = (
                    value.upper()
                    if value.upper()
                    in {
                        "NDLS",
                        "BCT",
                        "SBC",
                        "MAS",
                        "HWH",
                        "PNBE",
                        "CSTM",
                        "CSMT",
                        "BPL",
                        "LKO",
                        "JP",
                        "CNB",
                    }
                    else value.title()
                )
    return Draft(**data).model_dump(exclude_none=True)


def extract(message):
    today = now().date()
    result = rules(message, today)
    if connected():
        try:
            response = ollama(
                "chat",
                {
                    "model": MODEL,
                    "stream": False,
                    "format": Draft.model_json_schema(),
                    "messages": [
                        {
                            "role": "system",
                            "content": f"Extract only stated Indian railway journey fields. Today IST {today}. Use null for missing fields. Never suggest trains or availability.",
                        },
                        {"role": "user", "content": message},
                    ],
                },
            )
            draft = Draft.model_validate_json(response["message"]["content"])
            return draft.model_dump(exclude_none=True) | result, "Ollama"
        except (HTTPException, OSError, KeyError, TypeError, ValueError):
            pass
    return result, "Local rules"
