"""Ontario: IESO hourly output, by generator today and by fuel for past days."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from .clock import UTC, parse_time
from .http import SourceError, get
from .mix import Reading

SOURCE = {
    "name": "IESO (Ontario)",
    "url": "https://www.ieso.ca/power-data",
    "attribution": "Copyright © Independent Electricity System Operator, all rights "
    "reserved. Used subject to the IESO Terms of Use at www.ieso.ca. Converted to "
    "carbon intensity.",
    "license": "IESO Terms of Use",
    "license_url": "https://www.ieso.ca/Terms-of-Use",
}
ZONES = {"CA-ON": "Ontario"}
BASE = "https://reports-public.ieso.ca/public/"
DAY = BASE + "GenOutputCapability/PUB_GenOutputCapability_{:%Y%m%d}.xml"
EST = timezone(timedelta(hours=-5))  # the Ontario market has no daylight saving
FUELS = {
    "NUCLEAR": "nuclear",
    "GAS": "gas",
    "HYDRO": "hydro",
    "WIND": "wind",
    "SOLAR": "solar",
    "BIOFUEL": "biomass",
}
STORAGE_AND_CONTROL = {"OTHER", "CONTROL ACTIONS", "ELECTRICITY STORAGE", "STORAGE"}


def _tag(element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _find(element, name: str):
    return next((e for e in element.iter() if _tag(e) == name), None)


def parse(raw: bytes) -> list[Reading]:
    """One day's per-generator report. ``Hour`` n is the hour ending at n:00."""
    root = ET.fromstring(raw)
    day = _find(root, "Date")
    if day is None:
        raise SourceError("IESO: report format changed")
    midnight = parse_time(day.text).replace(tzinfo=EST)
    hours: dict[int, dict[str, float]] = {}
    for generator in (e for e in root.iter() if _tag(e) == "Generator"):
        kind = _find(generator, "FuelType").text
        if kind in STORAGE_AND_CONTROL:
            continue
        fuel = FUELS.get(kind, "other")
        for output in (e for e in generator.iter() if _tag(e) == "Output"):
            energy = _find(output, "EnergyMW")
            if energy is None or not energy.text:
                continue
            mix = hours.setdefault(int(_find(output, "Hour").text), {})
            mix[fuel] = mix.get(fuel, 0.0) + float(energy.text)
    return [
        Reading((midnight + timedelta(hours=h - 1)).astimezone(UTC), mix)
        for h, mix in sorted(hours.items())
    ]


def fetch(now: datetime) -> dict[str, list[Reading]]:
    today = now.astimezone(EST)
    readings: list[Reading] = []
    problem = None
    for back in range(8):
        try:
            readings += parse(get(DAY.format(today - timedelta(days=back))))
        except SourceError as err:  # today's file starts after the first hour
            problem = err
    if not readings:
        raise problem or SourceError("IESO: no data")
    return {"CA-ON": readings}
