#!/usr/bin/env python3
"""Validate data/regions.yaml.

    python scripts/validate_regions.py
    python scripts/validate_regions.py --electricitymaps-config PATH/config/zones

Checks the schema, that every region has at least one grid zone, coordinate
ranges, duplicates, and that low-confidence entries explain themselves. With
--electricitymaps-config (a checkout of electricitymaps/electricitymaps-contrib)
it also checks that each zone exists and that the region's coordinates fall
inside that zone's bounding box.

Exits 1 on errors. Warnings (for example a missing optional zone) are printed
but don't fail unless --strict is given.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rcci.regions import REGIONS_PATH, load_regions, load_zone_bboxes, validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate data/regions.yaml.")
    parser.add_argument("path", nargs="?", type=Path, default=REGIONS_PATH)
    parser.add_argument("--electricitymaps-config", type=Path, metavar="DIR")
    parser.add_argument(
        "--strict", action="store_true", help="treat warnings as errors"
    )
    args = parser.parse_args(argv)

    regions = load_regions(args.path)
    bboxes = (
        load_zone_bboxes(args.electricitymaps_config)
        if args.electricitymaps_config
        else None
    )
    report = validate(regions, bboxes)

    for w in report.warnings:
        print(f"warning: {w}")
    for e in report.errors:
        print(f"error: {e}")
    by_provider = {
        p: sum(r.get("provider") == p for r in regions) for p in ("aws", "gcp", "azure")
    }
    low = sum(r.get("confidence") == "low" for r in regions)
    print(
        f"{len(regions)} regions ({', '.join(f'{k} {v}' for k, v in by_provider.items())}), "
        f"{low} low confidence, {len(report.errors)} errors, {len(report.warnings)} warnings"
        + ("" if bboxes else " (zone codes not checked: pass --electricitymaps-config)")
    )
    failed = report.errors or (args.strict and report.warnings)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
