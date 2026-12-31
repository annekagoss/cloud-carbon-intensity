"""Great Britain: generation mix from the Carbon Intensity API (NESO).

Its own intensity figure leaves out lifecycle emissions, so the published mix
is used instead, with the same factors as everywhere else.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from .clock import parse_time
from .http import SourceError, get
from .mix import Reading

SOURCE = {
    "name": "Carbon Intensity API (Great Britain)",
    "url": "https://carbonintensity.org.uk/",
    "attribution": "Generation mix by the National Energy System Operator. "
    "Converted to carbon intensity.",
    "license": "CC BY 4.0",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
}
ZONES = {"GB": "GB"}
URL = "https://api.carbonintensity.org.uk/generation/{:%Y-%m-%dT%H:%MZ}/{:%Y-%m-%dT%H:%MZ}"
FUELS = {"biomass", "coal", "gas", "nuclear", "other", "hydro", "solar", "wind"}


def parse(raw: bytes) -> list[Reading]:
    out = []
    for period in json.loads(raw)["data"]:
        mix = {
            m["fuel"]: float(m["perc"])
            for m in period["generationmix"]
            if m["fuel"] in FUELS and m["perc"] is not None
        }
        out.append(Reading(parse_time(period["from"]), mix))
    return out


def fetch(now: datetime) -> dict[str, list[Reading]]:
    readings = parse(get(URL.format(now - timedelta(days=7, hours=2), now)))
    if not readings:
        raise SourceError("Carbon Intensity API: no data")
    return {"GB": readings}
