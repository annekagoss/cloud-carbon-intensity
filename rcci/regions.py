"""Load and validate data/regions.yaml (the cloud region → grid zone dataset)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

REGIONS_PATH = Path(__file__).resolve().parent.parent / "data" / "regions.yaml"

PROVIDERS = {"aws", "gcp", "azure"}
CONTINENTS = {"Africa", "Asia", "Europe", "North America", "Oceania", "South America"}
CONFIDENCE = {"high", "low"}
# EPA eGRID subregion acronyms (https://www.epa.gov/egrid/maps).
EGRID_SUBREGIONS = {
    "AKGD", "AKMS", "AZNM", "CAMX", "ERCT", "FRCC", "HIMS", "HIOA", "MROE",
    "MROW", "NEWE", "NWPP", "NYCW", "NYLI", "NYUP", "PRMS", "RFCE", "RFCM",
    "RFCW", "RMPA", "SPNO", "SPSO", "SRMV", "SRMW", "SRSO", "SRTV", "SRVC",
}  # fmt: skip

REQUIRED = {
    "provider": str,
    "region": str,
    "display_name": str,
    "city": str,
    "country": str,
    "continent": str,
    "lat": (int, float),
    "lon": (int, float),
    "confidence": str,
    "sources": list,
}
OPTIONAL = {
    "electricitymaps_zone": (str, type(None)),
    "watttime_region": (str, type(None)),
    "ember_country": (str, type(None)),
    "egrid_subregion": (str, type(None)),
    "restricted": bool,
    "note": (str, type(None)),
}
ZONE_FIELDS = (
    "electricitymaps_zone",
    "watttime_region",
    "ember_country",
    "egrid_subregion",
)
REGION_CODE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def load_regions(path: Path = REGIONS_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, list):
        raise TypeError(f"{path}: expected a list of regions")
    return data


def validate(regions: list, zone_bboxes: dict[str, tuple] | None = None) -> Report:
    """Check schema, zones, coordinates and duplicates.

    zone_bboxes, if given, maps Electricity Maps zone keys to
    ((min_lon, min_lat), (max_lon, max_lat)); it enables the zone-existence
    and coordinates-inside-zone checks.
    """
    report = Report()
    seen: set[tuple[str, str]] = set()
    for i, r in enumerate(regions):
        where = f"#{i}"
        if not isinstance(r, dict):
            report.errors.append(f"{where}: not a mapping")
            continue
        where = f"{r.get('provider')}:{r.get('region')}"
        _check_fields(r, where, report)
        key = (r.get("provider"), r.get("region"))
        if key in seen:
            report.errors.append(f"{where}: duplicate region")
        seen.add(key)
        _check_values(r, where, report)
        if zone_bboxes is not None:
            _check_zone(r, where, zone_bboxes, report)
    return report


def _check_fields(r: dict, where: str, report: Report) -> None:
    for name, kind in REQUIRED.items():
        if name not in r:
            report.errors.append(f"{where}: missing {name}")
        elif not isinstance(r[name], kind) or isinstance(r[name], bool):
            report.errors.append(f"{where}: {name} has the wrong type")
    for name, kind in OPTIONAL.items():
        if name in r and not isinstance(r[name], kind):
            report.errors.append(f"{where}: {name} has the wrong type")
    for name in r.keys() - REQUIRED.keys() - OPTIONAL.keys():
        report.errors.append(f"{where}: unknown field {name}")


def _check_values(r: dict, where: str, report: Report) -> None:
    if r.get("provider") not in PROVIDERS:
        report.errors.append(f"{where}: provider must be one of {sorted(PROVIDERS)}")
    if isinstance(r.get("region"), str) and not REGION_CODE.match(r["region"]):
        report.errors.append(f"{where}: region code looks malformed")
    if r.get("continent") not in CONTINENTS:
        report.errors.append(f"{where}: continent must be one of {sorted(CONTINENTS)}")
    if r.get("confidence") not in CONFIDENCE:
        report.errors.append(f"{where}: confidence must be high or low")

    lat, lon = r.get("lat"), r.get("lon")
    if isinstance(lat, (int, float)) and not -90 <= lat <= 90:
        report.errors.append(f"{where}: lat out of range")
    if isinstance(lon, (int, float)) and not -180 <= lon <= 180:
        report.errors.append(f"{where}: lon out of range")
    if lat == 0 and lon == 0:
        report.errors.append(f"{where}: coordinates are 0,0")

    if not any(r.get(f) for f in ZONE_FIELDS):
        report.errors.append(f"{where}: no grid zone mapped")
    if not r.get("electricitymaps_zone"):
        report.warnings.append(f"{where}: no Electricity Maps zone")
    ember = r.get("ember_country")
    if not ember:
        report.warnings.append(f"{where}: no Ember country")
    elif not re.fullmatch(r"[A-Z]{3}", ember):
        report.errors.append(
            f"{where}: ember_country must be an ISO 3166-1 alpha-3 code"
        )
    egrid = r.get("egrid_subregion")
    if egrid and egrid not in EGRID_SUBREGIONS:
        report.errors.append(f"{where}: unknown eGRID subregion {egrid}")
    if r.get("country") == "United States" and not egrid:
        report.warnings.append(f"{where}: US region without an eGRID subregion")
    if egrid and r.get("country") != "United States":
        report.errors.append(f"{where}: eGRID subregion on a non-US region")

    if r.get("confidence") == "low" and not r.get("note"):
        report.errors.append(f"{where}: low confidence needs a note explaining why")
    sources = r.get("sources")
    if isinstance(sources, list):
        if not sources:
            report.errors.append(f"{where}: sources is empty")
        for s in sources:
            if not isinstance(s, str) or not s.startswith("https://"):
                report.errors.append(f"{where}: source is not an https URL: {s!r}")


def _check_zone(r: dict, where: str, bboxes: dict[str, tuple], report: Report) -> None:
    zone = r.get("electricitymaps_zone")
    if not zone:
        return
    if zone not in bboxes:
        report.errors.append(f"{where}: unknown Electricity Maps zone {zone}")
        return
    bbox = bboxes[zone]
    if bbox is None:
        return
    (min_lon, min_lat), (max_lon, max_lat) = bbox
    lat, lon = r.get("lat"), r.get("lon")
    if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float))):
        return
    if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
        report.errors.append(
            f"{where}: coordinates {lat},{lon} are outside zone {zone}'s bounding box"
        )


def load_zone_bboxes(electricitymaps_config: Path) -> dict[str, tuple | None]:
    """Read zone keys and bounding boxes from an electricitymaps-contrib checkout.

    Pass the repository's config/zones directory. The data is read in place,
    not copied into this repository (it is AGPL-licensed).
    """
    out: dict[str, tuple | None] = {}
    for path in sorted(Path(electricitymaps_config).glob("*.yaml")):
        with open(path, encoding="utf-8") as fh:
            config = yaml.safe_load(fh) or {}
        bbox = config.get("bounding_box")
        out[path.stem] = (tuple(bbox[0]), tuple(bbox[1])) if bbox else None
    if not out:
        raise ValueError(f"no zone files found in {electricitymaps_config}")
    return out
