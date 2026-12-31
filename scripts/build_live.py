#!/usr/bin/env python3
"""Write a live latest.json from free public grid data. Needs only Python.

    python3 scripts/build_live.py               # writes data/live/
    python3 scripts/build_live.py --only gb ons

Starts from the committed data/latest.json (annual averages) and replaces the
value of every region that a live source covers. No API keys.

data/live/state.json remembers the last reading and nine days of hourly values
per grid. It covers for a source that is down, and provides the 7-day average
behind "cleaner than usual". Deleting it is safe.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so this runs without installing the package

from rcci.live import SOURCES
from rcci.live.clock import UTC
from rcci.live.mix import load_factors
from rcci.live.snapshot import build_live_snapshot, collect, refresh

LIVE = ROOT / "data" / "live"


def read_state(path: Path) -> dict:
    """Saved state, or nothing if it's missing or unreadable."""
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        return state["zones"] if state["version"] == 1 else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--annual", type=Path, default=ROOT / "data" / "latest.json")
    parser.add_argument("--out", type=Path, default=LIVE / "latest.json")
    parser.add_argument("--state", type=Path, default=LIVE / "state.json")
    parser.add_argument(
        "--only", nargs="+", choices=SOURCES, help="refresh just these sources"
    )
    args = parser.parse_args(argv)

    sources = {k: v for k, v in SOURCES.items() if not args.only or k in args.only}
    annual = json.loads(args.annual.read_text(encoding="utf-8"))
    now = datetime.now(UTC).replace(microsecond=0)
    print("Reading public grid data. This can take a few minutes.", flush=True)
    saved = read_state(args.state)
    readings = collect(sources, now, saved, lambda line: print(line, flush=True))
    state = saved | refresh(annual, sources, readings, load_factors(), saved, now)
    snapshot = build_live_snapshot(annual, SOURCES, state, now)
    live = sum(1 for r in snapshot["regions"] if (r["intensity"] or {}).get("mix"))
    if not live:
        print("No live source worked. Nothing was written.", file=sys.stderr)
        return 1

    for path, data in (
        (args.out, snapshot),
        (args.state, {"version": 1, "zones": state}),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    print(f"{args.out}: {live} of {len(snapshot['regions'])} regions have hourly data")
    return 0


if __name__ == "__main__":
    sys.exit(main())
