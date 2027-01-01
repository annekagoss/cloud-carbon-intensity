"""United States: EIA-930 hourly generation by balancing authority.

Uses the bulk file, which needs no API key. EIA publishes each day's hours the
next morning, so readings are roughly one to two days old.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta

from .clock import UTC
from .http import SourceError, get
from .mix import Reading

SOURCE = {
    "name": "EIA Hourly Electric Grid Monitor",
    "url": "https://www.eia.gov/electricity/gridmonitor/",
    "attribution": "Source: U.S. Energy Information Administration, Form EIA-930. "
    "Converted to carbon intensity.",
    "license": "Public domain",
    "license_url": "https://www.eia.gov/about/copyrights_reuse.php",
    "expected_lag_minutes": 60 * 60,
}
DAILY = True
# Electricity Maps zone → balancing authority code. WACM (Colorado and Wyoming)
# joined SPP's western balancing authority, SWPW, in 2026.
ZONES = {
    "US-CAL-CISO": "CISO",
    "US-CAL-LDWP": "LDWP",
    "US-CAR-SC": "SC",
    "US-MIDA-PJM": "PJM",
    "US-MIDW-MISO": "MISO",
    "US-NW-BPAT": "BPAT",
    "US-NW-GCPD": "GCPD",
    "US-NW-NEVP": "NEVP",
    "US-NW-PACE": "PACE",
    "US-NW-WACM": "SWPW",
    "US-SW-AZPS": "AZPS",
    "US-TEX-ERCO": "ERCO",
}
URL = (
    "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/"
    "EIA930_BALANCE_{year}_{half}.csv"
)
PREFIX = "Net Generation (MW) from "
# Storage columns are left out on purpose: that energy was counted when generated.
FUELS = {
    "Coal": "coal",
    "Natural Gas": "gas",
    "Nuclear": "nuclear",
    "All Petroleum Products": "oil",
    "Hydropower Excluding Pumped Storage": "hydro",
    "Solar without Integrated Battery Storage": "solar",
    "Solar with Integrated Battery Storage": "solar",
    "Wind without Integrated Battery Storage": "wind",
    "Wind with Integrated Battery Storage": "wind",
    "Geothermal": "geothermal",
    "Other Fuel Sources": "other",
    "Unknown Fuel Sources": "other",
}
KEEP = timedelta(days=11)


def half_years(now: datetime) -> list[tuple[int, str]]:
    """The current file, plus the previous one while the new one is short."""
    start = datetime(now.year, 1 if now.month <= 6 else 7, 1, tzinfo=UTC)
    dates = [now] + ([start - timedelta(days=1)] if now - start < KEEP else [])
    return [(d.year, "Jan_Jun" if d.month <= 6 else "Jul_Dec") for d in dates]


def parse(text: str, since: datetime) -> dict[str, list[Reading]]:
    rows = csv.reader(io.StringIO(text))
    header = next(rows)
    columns = {name: i for i, name in enumerate(header)}
    fuels = [
        (columns[PREFIX + f], to) for f, to in FUELS.items() if PREFIX + f in columns
    ]
    missing = {"Coal", "Natural Gas", "Nuclear"} - {
        f for f in FUELS if PREFIX + f in columns
    }
    if missing:
        raise SourceError(f"EIA: columns changed, missing {sorted(missing)}")
    ba, end = columns["Balancing Authority"], columns["UTC Time at End of Hour"]
    zones = {code: zone for zone, code in ZONES.items()}
    out: dict[str, list[Reading]] = {}
    for row in rows:
        if row[ba] not in zones:
            continue
        time = datetime.strptime(row[end], "%m/%d/%Y %I:%M:%S %p").replace(
            tzinfo=UTC
        ) - timedelta(hours=1)
        if time < since:
            continue
        mix: dict[str, float] = {}
        for i, fuel in fuels:
            if row[i]:
                value = float(row[i].replace(",", ""))
                mix[fuel] = mix.get(fuel, 0.0) + value
        if mix:
            out.setdefault(zones[row[ba]], []).append(Reading(time, mix))
    return out


def fetch(now: datetime) -> dict[str, list[Reading]]:
    out: dict[str, list[Reading]] = {}
    problem = None
    for year, half in half_years(now.astimezone(UTC)):
        try:
            raw = get(URL.format(year=year, half=half), timeout=120)
        except SourceError as err:  # a new half-year's file may not exist yet
            problem = err
            continue
        if raw.lstrip().startswith(b"<"):  # EIA answers with a web page instead
            problem = SourceError(f"EIA: no {year} {half} file")
            continue
        for zone, rows in parse(raw.decode("utf-8-sig"), now - KEEP).items():
            out.setdefault(zone, []).extend(rows)
    if not out:
        raise problem or SourceError("EIA: no rows")
    return out
