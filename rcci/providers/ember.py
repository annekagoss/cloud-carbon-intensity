"""Ember yearly electricity data: annual carbon intensity by country."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from .base import ANNUAL_DIR, AnnualFactor, read_extract

COLUMNS = ("ember_country", "year", "gco2e_per_kwh")


class EmberProvider:
    id = "ember"
    source: ClassVar[dict] = {
        "name": "Ember",
        "url": "https://ember-energy.org/data/yearly-electricity-data/",
        "attribution": "Yearly electricity data by Ember. Rounded for display.",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
    }

    def __init__(self, path: Path = ANNUAL_DIR / "ember.csv"):
        self._rates = read_extract(path, COLUMNS)

    def lookup(self, region: dict) -> AnnualFactor | None:
        zone = region.get("ember_country")
        if zone not in self._rates:
            return None
        year, value = self._rates[zone]
        return AnnualFactor(value, zone, year)
