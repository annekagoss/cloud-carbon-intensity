"""EPA eGRID: annual CO2e output emission rate by eGRID subregion (US)."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from .base import ANNUAL_DIR, AnnualFactor, read_extract

COLUMNS = ("egrid_subregion", "year", "co2e_lb_per_mwh")
# 1 lb = 453.59237 g exactly, and 1 MWh = 1000 kWh.
LB_PER_MWH_TO_G_PER_KWH = 453.59237 / 1000


class EgridProvider:
    id = "egrid"
    source: ClassVar[dict] = {
        "name": "EPA eGRID",
        "url": "https://www.epa.gov/egrid",
        "attribution": "United States Environmental Protection Agency (EPA), "
        "Emissions & Generation Resource Integrated Database (eGRID), 2023. "
        "Converted from lb/MWh.",
        "license": "Public domain",
        "license_url": "https://www.epa.gov/egrid/frequent-questions-about-egrid",
    }

    def __init__(self, path: Path = ANNUAL_DIR / "egrid.csv"):
        self._rates = read_extract(path, COLUMNS)

    def lookup(self, region: dict) -> AnnualFactor | None:
        zone = region.get("egrid_subregion")
        if zone not in self._rates:
            return None
        year, lb_per_mwh = self._rates[zone]
        return AnnualFactor(lb_per_mwh * LB_PER_MWH_TO_G_PER_KWH, zone, year)
