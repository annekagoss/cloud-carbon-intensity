#!/usr/bin/env python3
"""Write data/latest.json from annual averages (EPA eGRID and Ember).

    python scripts/build_latest.py
    python scripts/build_latest.py --out _site/data/latest.json

Reads only committed files (data/regions.yaml and data/annual/*.csv), so it
needs no network access and no API key. To pull newer source data, run
scripts/update_annual_factors.py first.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from rcci.providers import EgridProvider, EmberProvider
from rcci.regions import load_regions
from rcci.snapshot import build_snapshot, missing

DEFAULT_OUT = Path(__file__).resolve().parent.parent / "data" / "latest.json"


def parse_now(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise argparse.ArgumentTypeError("--now must include a timezone")
    return dt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--now", type=parse_now, help="generated_at (default: current time)"
    )
    args = parser.parse_args(argv)

    snapshot = build_snapshot(
        load_regions(), EgridProvider(), EmberProvider(), args.now or datetime.now(UTC)
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    total, none = len(snapshot["regions"]), missing(snapshot)
    print(f"{args.out}: {total - len(none)} of {total} regions have a value")
    for region_id in none:
        print(f"  no value: {region_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
