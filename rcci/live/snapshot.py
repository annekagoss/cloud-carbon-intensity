"""Lay live readings over the annual snapshot (docs/LATEST_JSON.md)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from . import mix as m
from .clock import UTC, parse_time

STALE_AFTER_MINUTES = 180
# Older than this isn't live in any useful sense. The annual average is shown.
MAX_AGE = timedelta(hours=72)
# How long a saved reading stands in when its source can't be reached.
MAX_SAVED_AGE = timedelta(hours=24)
# Sources that publish once a day (DAILY) are not downloaded every hour.
DAILY_INTERVAL = timedelta(hours=5)
KEEP_HOURS = timedelta(days=9)
NOT_COVERED = "No free public live source covers this grid."


def _checked(state: dict | None, now: datetime) -> timedelta:
    """Time since the zone's source last answered."""
    at = (state or {}).get("checked")
    return now - parse_time(at) if at else timedelta.max


def collect(
    sources: Mapping, now: datetime, saved: Mapping, log: Callable = print
) -> dict[str, list]:
    """Fetch every source. One that fails is reported and doesn't stop the rest."""
    recent = {
        source_id
        for source_id, module in sources.items()
        if getattr(module, "DAILY", False)
        and all(_checked(saved.get(z), now) < DAILY_INTERVAL for z in module.ZONES)
    }
    for source_id in recent:
        log(f"{source_id}: checked less than 5 hours ago, using saved data")
    sources = {k: v for k, v in sources.items() if k not in recent}

    def fetch(module):
        try:
            return module.fetch(now), None
        except Exception as err:  # noqa: BLE001 - any one source may break
            return {}, err

    readings: dict[str, list] = {}
    with ThreadPoolExecutor() as pool:
        jobs = {k: pool.submit(fetch, module) for k, module in sources.items()}
    for source_id, module in sources.items():
        result, err = jobs[source_id].result()
        readings.update(result)
        absent = sorted(module.ZONES.keys() - result.keys())
        log(
            f"{source_id}: {len(result)} of {len(module.ZONES)} grids"
            + (f", missing {', '.join(absent)}" if absent else "")
            + (f" ({err!r})" if err else "")
        )
    return readings


def refresh_zone(source_id, module, zone, readings, factors, saved, now) -> dict:
    """The zone's new saved state: ``latest`` intensity and recent ``hours``."""
    saved = saved or {}
    expected = {f for f, share in saved.get("mix_seen", {}).items() if share > 1}
    readings = [r for r in readings if r.time <= now]
    latest = m.latest_complete(readings, expected & set(m.FUELS))
    hours = {
        h: v
        for h, v in saved.get("hours", {}).items()
        if h >= m.hour_of(now - KEEP_HOURS)
    }
    if latest is None:
        return {**saved, "hours": hours}
    material = {f for f, share in m.shares(latest.mix).items() if share > 1}
    # Solar is zero at night, not missing, so this also holds after dark.
    hours.update(m.hourly(readings, material, factors))
    hours = {h: v for h, v in sorted(hours.items()) if h >= m.hour_of(now - KEEP_HOURS)}
    value = m.intensity(latest.mix, factors)
    average = m.usual(hours, latest.time)
    return {
        "checked": now.isoformat(),
        "latest": {
            "value": round(value, 1),
            "signal_type": "average",
            "source": source_id,
            "zone": module.ZONES[zone],
            "datetime": latest.time.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "period": None,
            "is_estimate": False,
            "estimation_method": None,
            "fallback": False,
            "fallback_reason": None,
            "mix": m.shares(latest.mix),
            "usual": None if average is None else round(average, 1),
            "compared_with_usual": m.compared_with_usual(value, average),
        },
        "mix_seen": m.shares(latest.mix),
        "hours": hours,
    }


def refresh(annual, sources, readings, factors, saved, now) -> dict[str, dict]:
    """New saved state for every zone that a source covers."""
    countries = {
        r["zones"].get("electricitymaps"): r["zones"].get("ember")
        for r in annual["regions"]
    }
    return {
        zone: refresh_zone(
            source_id,
            module,
            zone,
            readings.get(zone, []),
            m.factors_for(countries.get(zone), factors),
            saved.get(zone),
            now,
        )
        for source_id, module in sources.items()
        for zone in module.ZONES
    }


def _usable(state: dict | None, now: datetime) -> dict | None:
    latest = (state or {}).get("latest")
    if not latest:
        return None
    age = now - parse_time(latest["datetime"])
    reachable = _checked(state, now) <= timedelta(hours=6)
    return latest if age <= (MAX_AGE if reachable else MAX_SAVED_AGE) else None


def build_live_snapshot(annual, sources, state, now) -> dict:
    """Live values where there is one; the annual average, marked, elsewhere."""
    owner = {zone: s for s, module in sources.items() for zone in module.ZONES}
    used: dict[str, dict] = {}
    regions = []
    live_count = 0
    for region in annual["regions"]:
        zone = region["zones"].get("electricitymaps")
        yearly = region["intensity"]
        entry = {
            **region,
            "annual": yearly and {k: yearly[k] for k in ("value", "source", "period")},
        }
        live = _usable(state.get(zone), now)
        if live:
            entry["intensity"] = live
            used[live["source"]] = sources[live["source"]].SOURCE
            live_count += 1
        elif yearly:
            name = zone in owner and sources[owner[zone]].SOURCE["name"]
            entry["intensity"] = {
                **yearly,
                "fallback": True,
                "fallback_reason": f"{name} had no recent data at the last refresh."
                if name
                else NOT_COVERED,
            }
        if yearly:
            used[yearly["source"]] = annual["sources"][yearly["source"]]
        regions.append(entry)
    if live_count and "ember" in annual["sources"]:
        used["ember"] = annual["sources"]["ember"]  # its factors made the live values
    return {
        "schema_version": annual["schema_version"],
        "generated_at": now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "is_sample": False,
        "signal_type": "average",
        "unit": annual["unit"],
        "stale_after_minutes": STALE_AFTER_MINUTES,
        "notice": f"{live_count} of {len(regions)} regions have hourly data. The "
        "others show their annual average (hollow markers), where there is no "
        "free live reading. Some operators publish a day late; those regions say "
        "how old their data is.",
        "sources": {k: used[k] for k in sorted(used)},
        "regions": regions,
    }
