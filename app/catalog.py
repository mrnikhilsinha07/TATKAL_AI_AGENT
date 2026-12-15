"""Fictional timetables for the planning demo only."""

from datetime import timedelta

STATIONS = {
    "New Delhi": ["Delhi", "NDLS"],
    "Mumbai Central": ["Mumbai", "BCT", "MMCT"],
    "Chennai Central": ["Chennai", "MAS"],
    "Bengaluru": ["Bangalore", "SBC"],
    "Patna": ["PNBE"],
    "Jaipur": ["JP"],
    "Kolkata": ["Howrah", "HWH"],
    "Pune": [],
    "Hyderabad": ["HYB"],
}
ALIASES = {
    label.casefold(): name
    for name, codes in STATIONS.items()
    for label in [name, *codes]
}
ROUTES = [
    ("New Delhi", "Mumbai Central", 960),
    ("Chennai Central", "Bengaluru", 330),
    ("New Delhi", "Patna", 810),
    ("New Delhi", "Jaipur", 260),
    ("Patna", "Kolkata", 440),
    ("Mumbai Central", "Pune", 205),
    ("Hyderabad", "Bengaluru", 610),
]
SERVICES = [
    ("Sunrise", "07:15", 0, 0, ["2A", "3A", "CC", "1A"]),
    ("Twilight", "19:30", 55, 0, ["SL", "3A", "2A", "CC"]),
    ("Moonlight", "01:20", 100, 1, ["SL", "3A", "2A", "CC"]),
]


def station(value):
    return ALIASES.get(value.casefold(), value.casefold())


def build_catalog():
    trains = {}
    for a, b, duration in ROUTES:
        for source, destination in [(a, b), (b, a)]:
            for name, departure, extra, days, classes in SERVICES:
                number = str(99001 + len(trains))
                trains[number] = dict(
                    number=number,
                    name=f"{name} {destination} Express",
                    source=source,
                    destination=destination,
                    minutes=duration + extra,
                    departure=departure,
                    days=days,
                    classes=classes,
                )
    return trains


TRAINS = build_catalog()


def sample_start(trip):
    train = TRAINS.get(trip.train)
    if (
        not train
        or station(trip.source) != train["source"]
        or station(trip.destination) != train["destination"]
    ):
        raise ValueError("Choose a sample train matching the route")
    if trip.travel_class not in train["classes"]:
        raise ValueError("The sample train does not support this class")
    return trip.journey_date - timedelta(days=train["days"])
