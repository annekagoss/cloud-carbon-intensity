"""Turn a generation mix into a carbon intensity.

Every live source goes through the same steps, so regions served by different
grid operators are measured the same way.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .clock import UTC

FACTORS_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "data"
    / "annual"
    / "ember_fuels.csv"
)
COLUMNS = ("ember_country", "fuel", "year", "gco2e_per_kwh")
WORLD = "WORLD"
FUELS = (
    "coal",
    "gas",
    "oil",
    "biomass",
    "solar",
    "wind",
    "hydro",
    "nuclear",
    "geothermal",
    "other",
)

# A fuel this big over the last day must be reported before an hour is used.
MATERIAL_SHARE = 0.01
USUAL_WINDOW = timedelta(days=7)
MIN_USUAL_HOURS = 5 * 24
# Within ±15% of the 7-day average counts as usual.
USUAL_BAND = 0.15


@dataclass(frozen=True)
class Reading:
    """Average output by fuel (MW) for the period starting at ``time`` (UTC).

    A fuel the source hasn't reported yet is left out, not set to zero.
    Storage discharge and imports are never included.
    """

    time: datetime
    mix: dict[str, float]


def load_factors(path: Path = FACTORS_PATH) -> dict[str, dict[str, float]]:
    """Country → fuel → lifecycle gCO2eq/kWh, from Ember's yearly data."""
    out: dict[str, dict[str, float]] = {}
    with open(path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            out.setdefault(row["ember_country"], {})[row["fuel"]] = float(
                row["gco2e_per_kwh"]
            )
    if set(FUELS) - out.get(WORLD, {}).keys():
        raise ValueError(f"{path}: the {WORLD} rows must cover {FUELS}")
    return out


def factors_for(country: str | None, table: dict) -> dict[str, float]:
    """A country's own factors, and the world's for fuels it hardly uses."""
    return {**table[WORLD], **table.get(country, {})}


def intensity(mix: dict[str, float], factors: dict[str, float]) -> float | None:
    clean = {fuel: max(mw, 0.0) for fuel, mw in mix.items()}
    total = sum(clean.values())
    if total <= 0:
        return None
    return sum(mw * factors[fuel] for fuel, mw in clean.items()) / total


def shares(mix: dict[str, float]) -> dict[str, float]:
    """Percent by fuel, largest first, without fuels that round to zero."""
    clean = {fuel: max(mw, 0.0) for fuel, mw in mix.items()}
    total = sum(clean.values())
    pct = {f: round(100 * mw / total, 1) for f, mw in clean.items()} if total else {}
    return dict(sorted(((f, p) for f, p in pct.items() if p), key=lambda x: -x[1]))


def latest_complete(
    readings: Iterable[Reading], expected: Iterable[str] = ()
) -> Reading | None:
    """The newest reading that has every fuel that matters on this grid.

    Operators publish some fuels hours after others. An hour with, say, gas
    still missing would look far too clean. ``expected`` adds fuels known to
    matter from earlier refreshes.
    """
    readings = sorted(readings, key=lambda r: r.time)
    if not readings:
        return None
    since = readings[-1].time - timedelta(days=1)
    totals: dict[str, float] = {}
    for r in readings:
        if r.time >= since:
            for fuel, mw in r.mix.items():
                totals[fuel] = totals.get(fuel, 0.0) + max(mw, 0.0)
    floor = MATERIAL_SHARE * sum(totals.values())
    needed = {fuel for fuel, mw in totals.items() if mw > floor}
    if not needed:
        return None
    needed |= set(expected)
    return next((r for r in reversed(readings) if needed <= r.mix.keys()), None)


def hour_of(time: datetime) -> str:
    return time.astimezone(UTC).strftime("%Y-%m-%dT%H:00Z")


def hourly(
    readings: Iterable[Reading], fuels: set[str], factors: dict[str, float]
) -> dict[str, float]:
    """Hour → average intensity, from readings that have all of ``fuels``."""
    hours: dict[str, list[float]] = {}
    for r in readings:
        if fuels <= r.mix.keys():
            value = intensity(r.mix, factors)
            if value is not None:
                hours.setdefault(hour_of(r.time), []).append(value)
    return {h: round(sum(v) / len(v), 1) for h, v in sorted(hours.items())}


def usual(hours: dict[str, float], latest: datetime) -> float | None:
    """Average intensity over the 7 days before ``latest``.

    None with less than 5 days of hours to compare with.
    """
    start, end = hour_of(latest - USUAL_WINDOW), hour_of(latest)
    window = [v for h, v in hours.items() if start <= h < end]
    return sum(window) / len(window) if len(window) >= MIN_USUAL_HOURS else None


def compared_with_usual(value: float, average: float | None) -> str | None:
    if not average:
        return None
    ratio = value / average
    if ratio < 1 - USUAL_BAND:
        return "cleaner"
    if ratio > 1 + USUAL_BAND:
        return "dirtier"
    return "similar"
