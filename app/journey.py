from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.catalog import sample_start, station

IST = ZoneInfo("Asia/Kolkata")
ClassCode = Literal["SL", "3A", "2A", "1A", "CC"]


def now():
    return datetime.now(IST)


class Journey(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    mock: bool = Field(False, strict=True, exclude_if=lambda value: not value)
    source: str
    destination: str
    journey_date: date
    origin_date: date | None = None
    travel_class: ClassCode
    train: str = Field(default="", pattern=r"^(?:[0-9]{5})?$")
    passengers: int = Field(default=1, strict=True, ge=1, le=4)

    @field_validator("source", "destination")
    @classmethod
    def station(cls, value):
        value = " ".join(value.split())
        if (
            not 2 <= len(value) <= 60
            or not value[0].isalpha()
            or not all(c.isalpha() or c in " .-()'" for c in value)
        ):
            raise ValueError("Enter a station name or code (2–60 characters)")
        return value

    @model_validator(mode="after")
    def validate_route(self):
        if station(self.source) == station(self.destination):
            raise ValueError("Choose different stations")
        if self.journey_date < now().date():
            raise ValueError("Journey date has passed in India")
        if (
            self.origin_date
            and not 0 <= (self.journey_date - self.origin_date).days <= 7
        ):
            raise ValueError("Train start must be within seven days before boarding")
        if self.mock:
            self.origin_date = sample_start(self)
        return self


def opening(start: date, code: ClassCode):
    if code == "1A":
        return None
    hour = 11 if code == "SL" else 10
    return datetime.combine(start - timedelta(days=1), time(hour), IST)
