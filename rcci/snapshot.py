"""Build latest.json (docs/LATEST_JSON.md) from annual averages."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime

SCHEMA_VERSION = 1
# The page warns when generated_at is older than this. Annual figures change
# once a year, so the 180-minute default for hourly data would always warn.
STALE_AFTER_MINUTES = 400 * 24 * 60

# Shown only when both sources are in use. docs/METHODOLOGY.md has the detail.
BASIS_NOTICE = (
    "US values count emissions at power plants only. Values elsewhere also "
    "include fuel supply and equipment manufacturing, so US regions look "
    "somewhat cleaner by comparison."
)

REGION_FIELDS = (
    "provider",
    "region",
    "display_name",
    "city",
    "country",
    "continent",
    "lat",
    "lon",
)


def build_snapshot(regions: Iterable[dict], egrid, ember, now: datetime) -> dict:
    """US regions use eGRID and all others use Ember. No region gets a stand-in:
    if its source has no value, ``intensity`` is null and the page shows it as
    having no data."""
    used = {}
    entries = []
    for r in regions:
        provider = egrid if r["country"] == "United States" else ember
        factor = provider.lookup(r)
        if factor:
            used[provider.id] = provider.source
        entries.append(_entry(r, provider.id, factor))
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "is_sample": False,
        "signal_type": "static_annual",
        "unit": "gCO2eq/kWh",
        "stale_after_minutes": STALE_AFTER_MINUTES,
        "notice": BASIS_NOTICE if len(used) > 1 else None,
        "sources": {k: used[k] for k in sorted(used)},
        "regions": entries,
    }


def _entry(r: dict, source: str, factor) -> dict:
    zones = {
        "electricitymaps": r.get("electricitymaps_zone"),
        "ember": r.get("ember_country"),
        "egrid": r.get("egrid_subregion"),
    }
    return {
        "id": f"{r['provider']}:{r['region']}",
        **{k: r[k] for k in REGION_FIELDS},
        "zones": {k: v for k, v in zones.items() if v},
        "confidence": r["confidence"],
        "note": r.get("note"),
        "intensity": factor
        and {
            "value": round(factor.value, 1),
            "signal_type": "static_annual",
            "source": source,
            "zone": factor.zone,
            "datetime": f"{factor.year}-01-01T00:00:00Z",
            "period": str(factor.year),
            "is_estimate": True,
            "estimation_method": None,
            "fallback": False,
            "fallback_reason": None,
        },
    }


def missing(snapshot: dict) -> list[str]:
    return [r["id"] for r in snapshot["regions"] if r["intensity"] is None]
