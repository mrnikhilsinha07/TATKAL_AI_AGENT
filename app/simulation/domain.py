import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import agent
from app.catalog import ALIASES, TRAINS, station
from app.journey import Journey


class Passenger(BaseModel):
    """Only synthetic aliases enter the simulator, never vault names."""

    model_config = ConfigDict(extra="forbid", strict=True)
    alias: str = Field(pattern=r"^Test [A-D]$")
    age: int = Field(ge=1, le=120)
    gender: Literal["Female", "Male", "Transgender"]
    berth: Literal[
        "No preference", "Lower", "Middle", "Upper", "Side lower", "Side upper"
    ]


class Instruction(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=300)
    profiles: list[Passenger] = Field(min_length=1, max_length=4)
    preference: agent.Preference = "fast"
    model: agent.ModelName | None = None
    budget: agent.Budget | None = None
    scenario: Literal["normal", "alternate", "full", "decline", "lost"] = "normal"

    @model_validator(mode="after")
    def distinct(self):
        if len({p.alias for p in self.profiles}) != len(self.profiles):
            raise ValueError("Use distinct test profiles")
        return self


class Failure(Exception):
    """Safe reason to show in run history."""


def interpret_request(request):
    text = request.message.lower()
    if re.search(r"\b(?:password|otp|cvv|card|pin|upi|https?)\b|\d{6,}", text):
        raise Failure("Use a journey instruction only. Never enter credentials.")
    if re.search(
        r"(?<!\w)(?:-\d+|\d+\.\d+)\s*(passenger|seat|adult|ticket|people)", text
    ):
        raise Failure("Use a whole number of passengers from 1 to 4.")
    cleaned = text
    if re.search(
        r"\b(five|six|seven|eight|nine|ten) (passenger|ticket|seat|people|adult)",
        cleaned,
    ):
        raise Failure("Choose one to four passengers.")
    cleaned = re.sub(
        r"\b(\d+|one|two|three|four)\s+(?:travellers?|travelers?|persons?|pax)\b",
        r"\1 passengers",
        cleaned,
    )
    try:
        fields, mode, calls = agent.interpret(cleaned, request.model)
    except agent.Clarify as e:
        raise Failure(str(e))
    except (ValueError, OverflowError):
        raise Failure("Check the date, budget and passenger count (1–4).")
    return fields, mode, calls


def plan_journey(request, fields):
    fields = fields.copy()
    preference = fields.pop("preference", request.preference)
    budget = fields.pop("budget", request.budget)
    if request.budget is not None and budget != request.budget:
        raise Failure("Budget conflict. Match the instruction and budget field.")
    try:
        missing = [
            k.replace("_", " ")
            for k in ("source", "destination", "journey_date", "travel_class")
            if k not in fields
        ]
        if missing:
            raise Failure("Please specify " + ", ".join(missing) + ".")
        for key in ("source", "destination"):
            fields[key] = station(fields[key])
        trip = Journey(**fields)
    except (KeyError, ValueError, OverflowError):
        raise Failure(
            "Include two different stations, a valid date, class and 1–4 passengers."
        )
    if trip.source not in ALIASES.values() or trip.destination not in ALIASES.values():
        raise Failure("Use station names or codes from the simulated timetable.")
    if trip.travel_class == "1A":
        raise Failure("1A has no Tatkal option.")
    if trip.passengers > len(request.profiles):
        raise Failure("Enable enough test profiles for this party.")
    return trip, preference, budget


def plan(request):
    fields, mode, _ = interpret_request(request)
    trip, preference, _ = plan_journey(request, fields)
    return trip, preference, mode


def candidates(trip, preference, scenario, occupied, budget=None):
    options = [
        t
        for t in TRAINS.values()
        if t["source"] == trip.source
        and t["destination"] == trip.destination
        and trip.travel_class in t["classes"]
    ]
    if trip.train and not any(t["number"] == trip.train for t in options):
        raise Failure("Requested number is not a matching sample service.")

    if not options:
        return []
    # Fixed route-relative ranges keep scores comparable when a seat disappears.
    fares = [
        (300 + t["minutes"] // 2 - (140 if t["days"] else 0)) * trip.passengers
        for t in options
    ]
    durations = [t["minutes"] for t in options]

    def benefit(value, values):
        spread = max(values) - min(values)
        return (max(values) - value) / spread if spread else 1

    rows = []
    for t, fare in zip(options, fares):
        hour = int(t["departure"][:2])
        match = (preference == "morning" and 6 <= hour < 12) or (
            preference == "evening" and hour >= 17
        )
        timing = (
            1
            if match
            else (0 if preference in ("morning", "evening") else int(6 <= hour < 22))
        )
        seats = max(0, 4 - occupied.get(t["number"], 0))
        weights = {"fast": (50, 20, 10), "cheap": (15, 55, 10)}.get(
            preference, (20, 15, 45)
        )
        parts = dict(
            duration=round(weights[0] * benefit(t["minutes"], durations)),
            fare=round(weights[1] * benefit(fare, fares)),
            departure=weights[2] * timing,
            seats=5 * seats,
        )
        reasons = [
            f'{t["minutes"]} min',
            f'{t["departure"]} IST',
            f"{fare} total credits",
        ]
        if match:
            reasons.append("preferred departure")
        if fare == min(fares):
            reasons.append("lowest fare")
        if t["minutes"] == min(durations):
            reasons.append("fastest")
        if t["number"] == trip.train:
            reasons.append("requested train")
        over = budget is not None and fare > budget
        if over:
            reasons.append("over budget")
        rows.append(
            dict(
                t,
                seats=seats,
                fare=fare,
                score=sum(parts.values()),
                parts=parts,
                reason=" · ".join(reasons),
                over=over,
            )
        )
    rows.sort(
        key=lambda r: (r["over"], r["number"] != trip.train, -r["score"], r["minutes"])
    )
    for index, row in enumerate(rows):
        if scenario == "full" or (scenario == "alternate" and index == 0):
            row["score"] -= row["parts"]["seats"]
            row["parts"]["seats"] = row["seats"] = 0
        row["eligible"] = not row["over"] and row["seats"] >= trip.passengers
        row["reason"] += f' · {row["seats"]} simulated seats'
    return rows
