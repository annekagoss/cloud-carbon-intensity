"""Brazil: ONS open data, hourly output by power plant.

Published once a day, so readings are roughly 12 to 36 hours old. Includes
the operator's estimate of small distributed solar (MMGD).
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from .clock import UTC, parse_time
from .http import SourceError, get
from .mix import Reading

SOURCE = {
    "name": "ONS (Brazil)",
    "url": "https://dados.ons.org.br/dataset/geracao-usina-2",
    "attribution": "Hourly generation by plant, Operador Nacional do Sistema "
    "Elétrico. Converted to carbon intensity.",
    "license": "CC BY 4.0",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
    "expected_lag_minutes": 48 * 60,
}
DAILY = True
ZONES = {"BR-CS": "SE"}  # Southeast/Central-West subsystem

URL = (
    "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/geracao_usina_2_ho/"
    "GERACAO_USINA-2_{:%Y_%m}.csv"
)
BRASILIA = timezone(timedelta(hours=-3))
# Files run to 65 MB a month and are sorted by time, so the end is enough.
# Eight days are about 18 MB.
TAIL_BYTES = 22_000_000
FUELS = {
    "Hidráulica": "hydro",
    "Eólica": "wind",
    "Fotovoltaica": "solar",
    "Nuclear": "nuclear",
    "Gás": "gas",
    "Carvão": "coal",
    "Biomassa": "biomass",
    "Óleo Combustível": "oil",
    "Óleo Diesel": "oil",
    "Multi-Combustível Diesel/Óleo": "oil",
    "Outras Multi-Combustível": "other",
    "Resíduos Industriais": "other",
}


def parse(text: str, subsystem: str = "SE") -> list[Reading]:
    hours: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for row in csv.reader(io.StringIO(text), delimiter=";"):
        # The first line of a partial download is usually cut off.
        if len(row) != 12 or row[1].strip() != subsystem or not row[11]:
            continue
        hours[row[0]][FUELS.get(row[7], "other")] += float(row[11])
    return [
        Reading(
            parse_time(t).replace(tzinfo=BRASILIA).astimezone(UTC),
            dict(mix),
        )
        for t, mix in sorted(hours.items())
    ]


def fetch(now: datetime) -> dict[str, list[Reading]]:
    local = now.astimezone(BRASILIA)
    this_month = local.replace(day=1)
    months = [this_month]
    if local.day <= 9:
        months.insert(0, this_month - timedelta(days=1))
    readings: list[Reading] = []
    problem = None
    for month in months:
        try:
            raw = get(
                URL.format(month),
                headers={"Range": f"bytes=-{TAIL_BYTES}"},
                timeout=120,
            )
        except SourceError as err:  # a new month's file appears a day or two late
            problem = err
            continue
        readings += parse(raw.decode("utf-8", errors="replace"))
    if not readings:
        raise problem or SourceError("ONS: no rows")
    return {"BR-CS": readings}
