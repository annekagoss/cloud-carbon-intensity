"""What every annual provider returns, and how their committed extracts are read.

Each provider reads a small CSV in data/annual/ that
scripts/update_annual_factors.py extracts from the publisher's own file.
Values are stored in the publisher's unit and converted here.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path

ANNUAL_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "annual"


class ProviderError(ValueError):
    """A source file is missing, malformed or holds an implausible value."""


@dataclass(frozen=True)
class AnnualFactor:
    value: float  # gCO2eq/kWh
    zone: str
    year: int


def read_extract(path: Path, columns: tuple[str, str, str]) -> dict[str, tuple]:
    """Read ``zone, year, value`` rows into ``{zone: (year, value)}``.

    Fails loudly on anything unexpected: a silently dropped or misread row
    would put a wrong number on the map.
    """
    zone_col, year_col, value_col = columns
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            if tuple(reader.fieldnames or ()) != columns:
                raise ProviderError(
                    f"{path}: expected columns {columns}, got {reader.fieldnames}"
                )
            rows = list(reader)
    except FileNotFoundError as err:
        raise ProviderError(
            f"{path} not found; run scripts/update_annual_factors.py"
        ) from err
    out: dict[str, tuple] = {}
    for n, row in enumerate(rows, start=2):
        zone = row[zone_col]
        try:
            year, value = int(row[year_col]), float(row[value_col])
        except (TypeError, ValueError) as err:
            raise ProviderError(f"{path}:{n}: not a number: {row}") from err
        if not zone or zone in out:
            raise ProviderError(f"{path}:{n}: empty or duplicate zone {zone!r}")
        if not math.isfinite(value) or value < 0:
            raise ProviderError(f"{path}:{n}: value out of range: {value}")
        out[zone] = (year, value)
    if not out:
        raise ProviderError(f"{path}: no rows")
    return out
