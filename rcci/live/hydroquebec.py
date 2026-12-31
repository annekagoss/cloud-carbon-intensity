"""Québec: Hydro-Québec hourly generation. About a day of history."""

from __future__ import annotations

import json
from datetime import datetime
from zoneinfo import ZoneInfo

from .clock import UTC, parse_time
from .http import SourceError, get
from .mix import Reading

SOURCE = {
    "name": "Hydro-Québec",
    "url": "https://www.hydroquebec.com/documents-data/open-data/electricity-generation-quebec/",
    "attribution": "Generation by source, Hydro-Québec. Converted to carbon intensity. "
    "Non-commercial use only.",
    "license": "CC BY-NC 4.0",
    "license_url": "https://creativecommons.org/licenses/by-nc/4.0/",
    "expected_lag_minutes": 8 * 60,
}
ZONES = {"CA-QC": "Québec"}
URL = "https://www.hydroquebec.com/data/documents-donnees/donnees-ouvertes/json/production.json"
FUELS = {
    "hydraulique": "hydro",
    "eolien": "wind",
    "solaire": "solar",
    "thermique": "gas",
    # "Other renewables from independent producers": mostly biomass.
    "autres": "biomass",
}


def parse(raw: bytes) -> list[Reading]:
    zone = ZoneInfo("America/Montreal")
    out = []
    for hour in json.loads(raw)["details"]:
        values = hour["valeurs"]
        # Hours still to come are listed with a total of zero.
        if not values.get("total"):
            continue
        time = parse_time(hour["date"]).replace(tzinfo=zone)
        mix = {to: values[fr] for fr, to in FUELS.items() if values.get(fr) is not None}
        out.append(Reading(time.astimezone(UTC), mix))
    return out


def fetch(now: datetime) -> dict[str, list[Reading]]:
    readings = parse(get(URL))
    if not readings:
        raise SourceError("Hydro-Québec: no data")
    return {"CA-QC": readings}
