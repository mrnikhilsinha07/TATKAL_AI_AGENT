import json
import os
import re
from datetime import date, datetime, timedelta
from http.client import HTTPException
from typing import Annotated, Literal
from urllib.request import Request, HTTPRedirectHandler, ProxyHandler, build_opener

from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.catalog import ALIASES, STATIONS, station

from app.journey import ClassCode, now

MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
URL = "http://127.0.0.1:11434/api/"


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str | None = Field(None, min_length=2, max_length=60)
    destination: str | None = Field(None, min_length=2, max_length=60)
    journey_date: date | None = None
    travel_class: ClassCode | None = None
    passengers: int | None = Field(None, ge=1, le=4, strict=True)
    train: str | None = Field(None, pattern=r"^[0-9]{5}$")


MODEL_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]*(?:/[A-Za-z0-9][A-Za-z0-9._-]*)*(?::[A-Za-z0-9][A-Za-z0-9._-]*)?$"
ModelName = Annotated[str, Field(pattern=MODEL_PATTERN, max_length=128)]
Preference = Literal["fast", "morning", "evening", "cheap"]
Budget = Annotated[int, Field(strict=True, gt=0, le=99999)]
TOOLS = ("plan_journey", "select_passengers", "search_trains", "reserve_simulated")


class Context(Draft):
    budget: Budget | None = None
    preference: Preference | None = None

    @field_validator("source", "destination")
    @classmethod
    def valid_station(cls, v):
        if v is not None and (
            not v[0].isalpha() or any(not c.isalpha() and c not in " .-()'" for c in v)
        ):
            raise ValueError("Invalid station")
        return v


class Call(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Literal[
        "plan_journey", "select_passengers", "search_trains", "reserve_simulated"
    ]


class Response(Context):
    calls: list[Call] | None = Field(None, min_length=4, max_length=4)

    @field_validator("calls")
    @classmethod
    def safe_plan(cls, calls):
        if calls is not None:
            names = [c.name for c in calls]
            if (
                set(names) != set(TOOLS)
                or names[0] != TOOLS[0]
                or names[-1] != TOOLS[-1]
            ):
                raise ValueError("Invalid tool dependencies")
        return calls


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


# Never forward the prompt through a proxy or a redirected model endpoint.
local_http = build_opener(ProxyHandler({}), NoRedirect())


def ollama(path, payload=None):
    body = json.dumps(payload).encode() if payload else None
    request = Request(
        URL + path, data=body, headers={"Content-Type": "application/json"}
    )
    with local_http.open(request, timeout=12 if body else 1) as response:
        data = response.read(1048577)
        if len(data) > 1048576:
            raise ValueError("Oversized model response")
        return json.loads(data)


def sensitive(message):
    return bool(
        re.search(
            r"\b(?:password|otp|cvv|card|pin|upi|https?|passphrase|api[ _-]?key)\b|\d{6,}",
            message,
            re.I,
        )
    )


def models():
    try:
        return sorted(
            {
                entry["name"]
                for entry in ollama("tags")["models"]
                if re.fullmatch(MODEL_PATTERN, entry["name"])
                and len(entry["name"]) <= 128
                and not entry.get("remote_host")
                and not entry["name"].lower().endswith(("-cloud", ":cloud"))
            }
        )
    except (HTTPException, OSError, KeyError, TypeError, ValueError, RecursionError):
        return []


def connected():
    return MODEL in models()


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
            if data.get("travel_class", code) != code:
                raise Clarify("Choose just one travel class.")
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


class Clarify(ValueError):
    pass


def constraints(message):
    text = message.lower()
    values = {}
    times = {w for w in ("morning", "evening") if re.search(rf"\b{w}\b", text)}
    if len(times) > 1:
        raise Clarify("Choose morning or evening departure.")
    if times:
        values["preference"] = times.pop()
    elif "cheapest" in text or "lowest fare" in text:
        values["preference"] = "cheap"
    elif "fastest" in text:
        values["preference"] = "fast"
    pattern = r"(?i)(?:\b(?:budget(?: of| is)?|under|below|up to|max(?:imum)?|within|at most|less than)\s*[:=]?\s*(?:rs\.?|inr|₹)?|₹)\s*([0-9][0-9,]*)(?![0-9,.])"
    amounts = {
        int(m[1].replace(",", ""))
        - int(m[0].lower().startswith(("under", "below", "less than")))
        for m in re.finditer(pattern, message)
    }
    if len(amounts) > 1 or (amounts and not 0 < min(amounts) <= 99999):
        raise Clarify("Specify one positive total budget in whole test credits.")
    if amounts:
        values["budget"] = amounts.pop()
    if re.search(r"\bbudget\b", text) and "budget" not in values:
        raise Clarify("How many test credits can the whole party spend?")
    days = re.findall(
        r"\b(?:day after tomorrow|tomorrow|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d{4}-\d\d-\d\d|\d{1,2}/\d{1,2}/\d{4})\b",
        text,
    )
    if len(set(days)) > 1:
        raise Clarify("Choose a single journey date.")
    if (
        re.search(
            r"\b(?:under|below|max|within|at most|less than|up to)\s*(?:₹|rs\.?|inr)?\s*[-.\d]",
            text,
        )
        and "budget" not in values
    ):
        raise Clarify("Specify the total budget in positive whole credits.")
    if len(set(re.findall(r"\b\d{5}\b", re.sub(pattern, "", message)))) > 1:
        raise Clarify("Specify only one preferred train number.")
    if (
        len(
            set(
                re.findall(
                    r"\b(?:\d+|one|two|three|four)\b(?=\s+(?:passenger|seat|ticket|adult|people))",
                    text,
                )
            )
        )
        > 1
    ):
        raise Clarify("Specify one passenger count.")
    cleaned = re.sub(pattern + r"(?:\s+(?:test )?credits?)?", "", message, flags=re.I)
    cleaned = re.sub(
        r"\b(?:fastest|cheapest|lowest fare|morning|evening|prefer|preferred)\b",
        " ",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(
        r"\bfor (one|two|three|four|[1-9])\b(?=\s*(?:$|in\b|passengers?\b))(?!(?:\s+passengers?))",
        r"for \1 passengers",
        cleaned,
        flags=re.I,
    )
    return cleaned.strip(), values


def interpret(message, model=None, context=None):
    today = now().date()
    cleaned, limits = constraints(message)
    result = rules(cleaned, today) | limits
    # A station correction is a patch, not a new two-station route.
    names = "|".join(map(re.escape, sorted(ALIASES, key=len, reverse=True)))
    route = re.search(rf"\b({names})\s+to\s+({names})\b", cleaned, re.I)

    def label(value):
        return (
            value.upper()
            if len(value) <= 5
            and value.upper()
            in {code for codes in STATIONS.values() for code in codes if code.isupper()}
            else value.title()
        )

    if route:
        result.update(source=label(route[1]), destination=label(route[2]))
    else:
        if re.match(
            r"^(?:make it|change|switch|set|move|update|instead|go)\b", cleaned, re.I
        ):
            result.pop("source", None)
            result.pop("destination", None)
        for m in re.finditer(
            rf"\b(from|to|destination|source|start at)(?: is| to)?\s+({names})\b",
            cleaned,
            re.I,
        ):
            key = (
                "source"
                if m[1].lower() in {"from", "source", "start at"}
                else "destination"
            )
            result[key] = label(m[2])
    selected = model or MODEL
    online = selected != "rules" and (
        connected() if selected == MODEL else selected in models()
    )
    if online:
        try:
            prior = (
                context.model_dump(mode="json", exclude_none=True) if context else {}
            )
            response = ollama(
                "chat",
                {
                    "model": selected,
                    "stream": False,
                    "format": Response.model_json_schema(),
                    "options": {"temperature": 0},
                    "messages": [
                        {
                            "role": "system",
                            "content": f"Extract only explicitly supplied train journey updates. Today IST {today}. Use null for missing values. Budget is total test credits. Prior fields: {json.dumps(prior)}. Return calls for plan_journey first, search_trains and select_passengers once each in either order, reserve_simulated last. No URLs, payments, or inventory.",
                        },
                        {"role": "user", "content": message},
                    ],
                },
            )
            parsed = Response.model_validate_json(
                response["message"]["content"], strict=True
            )
            if not parsed.model_dump(exclude_none=True):
                raise ValueError("Empty model result")
            if parsed.journey_date and parsed.journey_date < today:
                raise ValueError("Model returned an expired date")
            if (
                parsed.source
                and parsed.destination
                and station(parsed.source) == station(parsed.destination)
            ):
                raise ValueError("Model returned a circular route")
            extra = parsed.model_dump(exclude_none=True, exclude={"calls"})
            calls = tuple(c.name for c in parsed.calls) if parsed.calls else TOOLS
            return extra | result, "Ollama", calls
        except (
            HTTPException,
            OSError,
            KeyError,
            TypeError,
            ValueError,
            RecursionError,
        ):
            pass
    return result, "Local rules", TOOLS


def extract(message):
    fields, mode, _ = interpret(message)
    return fields, mode


def converse(message, model, context):
    patch, mode, _ = interpret(message, model, context)
    prior = context.model_dump(exclude_none=True)
    if any(
        k in patch and station(patch[k]) != station(prior.get(k, ""))
        for k in ("source", "destination")
    ):
        prior.pop("train", None)
    merged = Context(**(prior | patch)).model_dump(exclude_none=True)
    if merged.get("source") and station(merged["source"]) == station(
        merged.get("destination", "")
    ):
        raise Clarify("Source and destination must differ.")
    if merged.get("journey_date", now().date()) < now().date():
        raise Clarify("Choose a date that has not passed in India.")
    missing = [
        name
        for name in ("source", "destination", "journey_date", "travel_class")
        if name not in merged
    ]
    return dict(fields=patch, context=merged, missing=missing, mode=mode)
