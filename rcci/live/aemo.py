"""Australia (NEM states): AEMO's 5-minute unit output plus rooftop solar.

NEMWEB has only about two days of history, too little to say what is usual.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import datetime, timedelta, timezone

from .clock import UTC
from .http import SourceError, get
from .mix import Reading

SOURCE = {
    "name": "AEMO (Australia)",
    "url": "https://www.nemweb.com.au/",
    "attribution": "Generator output and rooftop solar, © Australian Energy Market "
    "Operator (AEMO). Converted to carbon intensity.",
    "license": "AEMO general permission",
    "license_url": "https://aemo.com.au/privacy-and-legal-notices/copyright-permissions",
}
ZONES = {"AU-NSW": "NSW1", "AU-VIC": "VIC1"}

HOST = "https://nemweb.com.au"
UNITS = f"{HOST}/Reports/Current/CDEII/CO2EII_AVAILABLE_GENERATORS.CSV"
SCADA = f"{HOST}/Reports/Current/Dispatch_SCADA/"
ROOFTOP = f"{HOST}/Reports/Current/ROOFTOP_PV/ACTUAL/"
AEST = timezone(timedelta(hours=10))  # NEM time has no daylight saving
FUELS = {
    "black coal": "coal",
    "brown coal": "coal",
    "natural gas (pipeline)": "gas",
    "coal seam methane": "gas",
    "coal mine waste gas": "gas",
    "ethane": "gas",
    "diesel oil": "oil",
    "kerosene - non aviation": "oil",
    "landfill biogas methane": "biomass",
    "biomass and industrial materials": "biomass",
    "bagasse": "biomass",
    "other biofuels": "biomass",
    "solar": "solar",
    "wind": "wind",
    "hydro": "hydro",
    "battery storage": None,
}
# Pumps at Wivenhoe, Tumut 3 and Shoalhaven. AEMO reports the power they use as
# a positive number, like a generator's output.
PUMPS = {"PUMP1", "PUMP2", "SNOWYP", "SHPUMP"}
# Units AEMO lists no fuel for are ignored, but not if they matter.
MAX_UNKNOWN_SHARE = 0.05


def _time(text: str) -> datetime:
    return datetime.strptime(text, "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)


def rows(text: str) -> list[list[str]]:
    return [r for r in csv.reader(io.StringIO(text)) if r and r[0] == "D"]


def parse_units(text: str) -> dict[str, tuple[str, str]]:
    """Unit id → (region, energy source)."""
    return {r[5]: (r[7], r[9].strip().lower()) for r in rows(text)}


def parse(units: dict, scada: str, rooftop: str) -> dict[str, list[Reading]]:
    solar = {r[5]: float(r[6]) for r in rows(rooftop) if r[6]}
    output = [r for r in rows(scada) if r[5] not in PUMPS]
    if not output:
        raise SourceError("AEMO: empty output file")
    unknown = sum(
        max(float(r[6] or 0), 0) for r in output if units.get(r[5], ("", ""))[1] == ""
    )
    total = sum(max(float(r[6] or 0), 0) for r in output)
    if unknown > MAX_UNKNOWN_SHARE * total:
        raise SourceError(f"AEMO: {unknown:.0f} of {total:.0f} MW has no known fuel")
    time = _time(output[0][4])
    out = {}
    for zone, region in ZONES.items():
        if region not in solar:
            continue
        mix = {"solar": solar[region]}
        for r in output:
            where, source = units.get(r[5], ("", ""))
            if where != region or not r[6]:
                continue
            fuel = FUELS.get(source, "other")
            if fuel:
                mix[fuel] = mix.get(fuel, 0.0) + max(float(r[6]), 0.0)
        out[zone] = [Reading(time.astimezone(UTC), mix)]
    return out


def _links(url: str, pattern: str) -> dict[str, str]:
    """Timestamp in the file name (yyyymmddhhmm) → file URL."""
    page = get(url).decode("utf-8", errors="replace")
    return {
        t: url + name for name, t in re.findall(rf">({pattern})<", page, re.IGNORECASE)
    }


def _unzip(url: str) -> str:
    with zipfile.ZipFile(io.BytesIO(get(url))) as z:
        return z.read(z.namelist()[0]).decode("utf-8")


def fetch(now: datetime) -> dict[str, list[Reading]]:
    roof = _links(ROOFTOP, r"PUBLIC_ROOFTOP_PV_ACTUAL_MEASUREMENT_(\d{12})00_\d+\.zip")
    scada = _links(SCADA, r"PUBLIC_DISPATCHSCADA_(\d{12})_\d+\.zip")
    if not roof or not scada:
        raise SourceError("AEMO: file listing changed")
    # Rooftop solar is averaged over the half hour that starts 30 minutes
    # before its file's time. Pair it with unit output from inside that period.
    rooftop = _unzip(roof[max(roof)])
    half_hour_end = _time(rows(rooftop)[0][4])
    wanted = f"{half_hour_end - timedelta(minutes=15):%Y%m%d%H%M}"
    earlier = [t for t in scada if t <= wanted]
    if not earlier:
        raise SourceError("AEMO: no unit output matching the rooftop solar period")
    units = parse_units(get(UNITS).decode("utf-8", errors="replace"))
    return parse(units, _unzip(scada[max(earlier)]), rooftop)
