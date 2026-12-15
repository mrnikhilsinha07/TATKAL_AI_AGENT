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
    preference: Literal["fast", "morning", "evening"] = "fast"
    scenario: Literal["normal", "alternate", "full", "decline"] = "normal"

    @model_validator(mode="after")
    def distinct(self):
        if len({p.alias for p in self.profiles}) != len(self.profiles):
            raise ValueError("Use distinct test profiles")
        return self


class Failure(Exception):
    """Safe reason to show in run history."""


def plan(request):
    text = request.message.lower()
    if re.search(r"\b(?:password|otp|cvv|card|pin|upi|https?)\b|\d{6,}", text):
        raise Failure("Use a journey instruction only. Never enter credentials.")
    preference = request.preference
    for word, choice in [
        ("morning", "morning"),
        ("evening", "evening"),
        ("fastest", "fast"),
    ]:
        if re.search(rf"\b{word}\b", text):
            preference = choice
    if re.search(
        r"(?<!\w)(?:-\d+|\d+\.\d+)\s*(passenger|seat|adult|ticket|people)", text
    ):
        raise Failure("Use a whole number of passengers from 1 to 4.")
    cleaned = re.sub(r"\b(morning|evening|fastest|prefer|preferred)\b", " ", text)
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
        fields, mode = agent.extract(cleaned)
        # Normalize known aliases even when the request includes introductory words.
        names = "|".join(map(re.escape, sorted(ALIASES, key=len, reverse=True)))
        route = re.search(rf"\b({names})\s+to\s+({names})\b", cleaned)
        if route:
            fields.update(source=route[1], destination=route[2])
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
    return trip, preference, mode


def candidates(trip, preference, scenario, occupied):
    options = [
        t
        for t in TRAINS.values()
        if t["source"] == trip.source
        and t["destination"] == trip.destination
        and trip.travel_class in t["classes"]
    ]
    if trip.train and not any(t["number"] == trip.train for t in options):
        raise Failure("Requested number is not a matching sample service.")

    def rank(t):
        hour = int(t["departure"][:2])
        match = (
            preference == "fast"
            or (preference == "morning" and 6 <= hour < 12)
            or (preference == "evening" and hour >= 17)
        )
        return (t["number"] != trip.train, not match, t["minutes"])

    rows = []
    for i, t in enumerate(sorted(options, key=rank)):
        seats = max(0, 4 - occupied.get(t["number"], 0))
        if scenario == "full" or (scenario == "alternate" and i == 0):
            seats = 0
        rows.append(
            dict(t, seats=seats, fare=(300 + t["minutes"] // 2) * trip.passengers)
        )
    return rows
