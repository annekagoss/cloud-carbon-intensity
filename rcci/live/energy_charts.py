"""Europe: Energy-Charts (Fraunhofer ISE), generation by type per country.

National figures, usually a few hours behind. Only today's data is requested:
longer ranges often time out. Earlier hours come from the saved state.
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .clock import UTC
from .http import SourceError, get
from .mix import MATERIAL_SHARE, Reading

SOURCE = {
    "name": "Energy-Charts (Europe)",
    "url": "https://www.energy-charts.info/",
    "attribution": "Generation by type, energy-charts.info (Fraunhofer ISE). "
    "Converted to carbon intensity.",
    "license": "CC BY 4.0",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
    "expected_lag_minutes": 12 * 60,
}
# Electricity Maps zone → country. Italy, Norway, Sweden and Denmark are split
# into smaller zones there, but only have national figures here.
ZONES = {
    "AT": "AT",
    "BE": "BE",
    "CH": "CH",
    "DE": "DE",
    "DK-DK2": "DK",
    "ES": "ES",
    "FI": "FI",
    "FR": "FR",
    "IE": "IE",
    "IT-NO": "IT",
    "NL": "NL",
    "NO-NO1": "NO",
    "NO-NO2": "NO",
    "PL": "PL",
    "SE-SE3": "SE",
}
URL = "https://api.energy-charts.info/public_power?country={}"
MAX_SECONDS = 90
FUELS = {
    "Nuclear": "nuclear",
    "Hydro Run-of-River": "hydro",
    "Hydro water reservoir": "hydro",
    "Biomass": "biomass",
    "Fossil brown coal / lignite": "coal",
    "Fossil hard coal": "coal",
    "Fossil coal-derived gas": "coal",
    "Fossil peat": "coal",
    "Fossil oil shale": "coal",
    "Fossil oil": "oil",
    "Fossil gas": "gas",
    "Geothermal": "geothermal",
    "Others": "other",
    "Waste": "other",
    "Other renewables": "biomass",
    "Wind offshore": "wind",
    "Wind onshore": "wind",
    "Solar": "solar",
}
# Not generation, or energy already counted when it was first generated.
IGNORED = {
    "Hydro pumped storage",
    "Hydro pumped storage consumption",
    "Battery",
    "Battery consumption",
    "Cross border electricity trading",
    "Load",
    "Residual load",
    "Renewable share of load",
    "Renewable share of generation",
}


def parse(raw: bytes) -> list[Reading]:
    data = json.loads(raw)
    series = {
        p["name"]: p["data"]
        for p in data["production_types"]
        if p["name"] not in IGNORED
    }
    sums = {name: sum(max(v or 0, 0) for v in vs) for name, vs in series.items()}
    floor = MATERIAL_SHARE * sum(sums.values())
    out = []
    for i, seconds in enumerate(data["unix_seconds"]):
        mix: dict[str, float] = {}
        unreported = set()
        for name, values in series.items():
            fuel = FUELS.get(name, "other")
            if values[i] is not None:
                mix[fuel] = mix.get(fuel, 0.0) + max(values[i], 0.0)
            elif sums[name] > floor:
                unreported.add(fuel)
        # Part of a fuel (say lignite without hard coal) isn't the fuel.
        out.append(
            Reading(
                datetime.fromtimestamp(seconds, UTC),
                {f: mw for f, mw in mix.items() if f not in unreported},
            )
        )
    return out


def _country(code: str, deadline: float) -> list[Reading] | None:
    if time.monotonic() > deadline:
        return None
    try:
        return parse(get(URL.format(code.lower()), timeout=30, attempts=1))
    except (SourceError, ValueError, KeyError):
        return None


def fetch(now: datetime) -> dict[str, list[Reading]]:
    """Two requests at a time, for about two minutes at most.

    The service is sometimes very slow. A country that fails keeps its saved
    reading and is tried again at the next refresh. The order changes every hour
    so that the same countries aren't always last.
    """
    countries = sorted(set(ZONES.values()))
    first = (now.hour * 5) % len(countries)
    countries = countries[first:] + countries[:first]
    deadline = time.monotonic() + MAX_SECONDS
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda c: (c, _country(c, deadline)), countries))
    done = {code: rows for code, rows in results if rows}
    return {zone: done[code] for zone, code in ZONES.items() if code in done}
