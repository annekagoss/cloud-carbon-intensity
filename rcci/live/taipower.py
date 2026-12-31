"""Taiwan: Taipower output by unit, every 10 minutes. No history."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from .clock import UTC, parse_time
from .http import SourceError, get
from .mix import Reading

SOURCE = {
    "name": "Taipower (Taiwan)",
    "url": "https://data.gov.tw/en/datasets/8931",
    "attribution": "Generation by unit, Taiwan Power Company. Converted to carbon "
    "intensity.",
    "license": "Open Government Data License, version 1.0",
    "license_url": "https://data.gov.tw/en/license",
}
ZONES = {"TW": "Taiwan"}
URL = "https://service.taipower.com.tw/data/opendata/apply/file/d006001/001.json"
TAIPEI = timezone(timedelta(hours=8))
SUBTOTAL = "小計"
FUELS = {
    "核能": "nuclear",
    "燃煤": "coal",
    "民營電廠-燃煤": "coal",
    "燃氣": "gas",
    "民營電廠-燃氣": "gas",
    "燃料油": "oil",
    "輕油": "oil",
    "汽電共生": "other",  # cogeneration, mostly coal and gas
    "水力": "hydro",
    "風力": "wind",
    "太陽能": "solar",
    "其它再生能源": "biomass",
    "儲能": None,  # storage discharge
    "儲能負載": None,  # storage charging
}


def parse(raw: bytes) -> list[Reading]:
    data = json.loads(raw.decode("utf-8-sig"))
    time = parse_time(data["DateTime"]).replace(tzinfo=TAIPEI)
    mix: dict[str, float] = {}
    for unit in data["aaData"]:
        if not unit["機組名稱"].startswith(SUBTOTAL):
            continue
        # Some names carry an English part or stray markup after the Chinese.
        kind = unit["機組類型"].split("(")[0].split("<")[0].strip()
        fuel = FUELS.get(kind, "other")
        value = unit["淨發電量(MW)"].split("(")[0].replace(",", "").strip()
        if fuel and value not in {"", "N/A", "-"}:
            mix[fuel] = mix.get(fuel, 0.0) + float(value)
    if not {"coal", "gas"} <= mix.keys():
        raise SourceError("Taipower: format changed")
    return [Reading(time.astimezone(UTC), mix)]


def fetch(now: datetime) -> dict[str, list[Reading]]:
    return {"TW": parse(get(URL))}
