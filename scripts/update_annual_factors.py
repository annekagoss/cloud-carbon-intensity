#!/usr/bin/env python3
"""Refresh data/annual/*.csv from the publishers' own files.

    pip install -e ".[update]"
    python scripts/update_annual_factors.py                  # download both
    python scripts/update_annual_factors.py --ember-file release.csv \\
        --egrid-file egrid.xlsx                              # use local copies

Then run scripts/build_latest.py. Values are copied exactly as published:
Ember in gCO2e/kWh, eGRID in lb CO2e/MWh.

Ember publishes a corrected file about twice a month at a fixed URL. EPA
publishes eGRID under a new URL each time; update EGRID_URL from
https://www.epa.gov/egrid/detailed-data when there is a newer one.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import urllib.request
from pathlib import Path

from rcci.live import mix
from rcci.providers import egrid, ember
from rcci.providers.base import ANNUAL_DIR, ProviderError

EMBER_URL = "https://files.ember-energy.org/public-downloads/generation/outputs/release_generation_yearly_global.csv"
EGRID_URL = (
    "https://www.epa.gov/system/files/documents/2025-06/egrid2023_data_rev2.xlsx"
)


def extract_ember(raw: bytes) -> list[tuple]:
    """Each country's most recent published year of overall intensity."""
    latest: dict[str, tuple[int, str]] = {}
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        code, value = row["ISO 3 code"], row["Emissions intensity (gCO2e/kWh)"]
        if row["Electricity source"] != "Total generation" or not code or not value:
            continue
        year = int(row["Year"])
        if code in latest and latest[code][0] == year:
            raise ProviderError(f"Ember: two {year} rows for {code}")
        if code not in latest or year > latest[code][0]:
            latest[code] = (year, value)
    if not latest:
        raise ProviderError("Ember: no intensity rows found; has the format changed?")
    return [(code, *latest[code]) for code in sorted(latest)]


EMBER_FUELS = {
    "Coal": "coal",
    "Gas": "gas",
    "Other fossil": "oil",
    "Bioenergy": "biomass",
    "Solar": "solar",
    "Wind": "wind",
    "Hydro": "hydro",
    "Nuclear": "nuclear",
    "Other renewables": "geothermal",
}
BURNED = {"coal", "gas", "oil", "biomass"}
# Ember rounds, so intensities of tiny amounts are unreliable.
MIN_TWH = 0.5


def extract_ember_fuels(raw: bytes) -> list[tuple]:
    """Emission intensity by fuel, for each country's latest complete year.

    "other" is the average of everything the country burns. It's for generation
    that a live source doesn't identify, which is mostly small thermal plants.
    """
    data: dict[str, dict[int, dict[str, tuple[float, float, str]]]] = {}
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        code = mix.WORLD if row["Area"] == "World" else row["ISO 3 code"]
        fuel = EMBER_FUELS.get(row["Electricity source"])
        value = row["Emissions intensity (gCO2e/kWh)"]
        if not code or not fuel or not value:
            continue
        twh, mt = float(row["Generation (TWh)"]), float(row["Emissions (MtCO2e)"])
        years = data.setdefault(code, {})
        years.setdefault(int(row["Year"]), {})[fuel] = (twh, mt, value)
    out = []
    for code, years in sorted(data.items()):
        year = max(years)
        fuels = years[year]
        out += [
            (code, fuel, year, value)
            for fuel, (twh, _, value) in sorted(fuels.items())
            if twh >= MIN_TWH
        ]
        twh = sum(fuels[f][0] for f in BURNED & fuels.keys())
        mt = sum(fuels[f][1] for f in BURNED & fuels.keys())
        if twh >= MIN_TWH:
            out.append((code, "other", year, round(1000 * mt / twh, 3)))
    if not any(row[0] == mix.WORLD for row in out):
        raise ProviderError("Ember: no world rows by fuel; has the format changed?")
    return out


def extract_egrid(raw: bytes) -> list[tuple]:
    """Total CO2e output emission rate from the subregion sheet (SRLyy)."""
    import openpyxl

    book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    sheets = [s for s in book.sheetnames if re.fullmatch(r"SRL\d\d", s)]
    if len(sheets) != 1:
        raise ProviderError(f"eGRID: expected one SRLyy sheet in {book.sheetnames}")
    rows = book[sheets[0]].iter_rows(values_only=True)
    names, codes = next(rows), next(rows)
    col = {code: i for i, code in enumerate(codes)}
    name = names[col["SRC2ERTA"]]
    if "CO2 equivalent total output emission rate (lb/MWh)" not in name:
        raise ProviderError(f"eGRID: SRC2ERTA is now {name!r}")
    return sorted(
        (r[col["SUBRGN"]], r[col["YEAR"]], r[col["SRC2ERTA"]])
        for r in rows
        if r[col["SUBRGN"]]
    )


def get(url: str, local: Path | None) -> bytes:
    if local:
        return local.read_bytes()
    print(f"downloading {url}")
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def write(path: Path, columns: tuple, rows: list[tuple], year: int = 1) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)
    years = sorted({row[year] for row in rows})
    print(f"{path}: {len(rows)} rows, data years {years[0]} to {years[-1]}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ember-file", type=Path, help="use this instead of EMBER_URL")
    parser.add_argument("--egrid-file", type=Path, help="use this instead of EGRID_URL")
    parser.add_argument("--out-dir", type=Path, default=ANNUAL_DIR)
    args = parser.parse_args(argv)

    # Extract both before writing, so a bad download changes nothing.
    ember_raw = get(EMBER_URL, args.ember_file)
    ember_rows = extract_ember(ember_raw)
    fuel_rows = extract_ember_fuels(ember_raw)
    egrid_rows = extract_egrid(get(EGRID_URL, args.egrid_file))
    write(args.out_dir / "ember.csv", ember.COLUMNS, ember_rows)
    write(args.out_dir / "ember_fuels.csv", mix.COLUMNS, fuel_rows, year=2)
    write(args.out_dir / "egrid.csv", egrid.COLUMNS, egrid_rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
