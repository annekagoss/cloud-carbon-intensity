#!/usr/bin/env python3
"""Serve the static site locally, the same way it will be laid out when deployed.

    python scripts/serve_site.py            # http://127.0.0.1:8000/
    python scripts/serve_site.py --sample   # always use freshly generated sample data
    python scripts/serve_site.py --data data/sample/latest.json

``site/`` is served at ``/``. ``/data/latest.json`` is ``data/latest.json`` if
it exists. Otherwise it's a freshly generated sample (current timestamps),
which the page labels "Sample data". Standard library only.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
from datetime import UTC, datetime
from pathlib import Path

# scripts/ is on sys.path when this file is run as a script.
from make_sample_latest import build_sample

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DATA = ROOT / "data"


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, data_file: Path | None, force_sample: bool, **kwargs):
        self.data_file = data_file
        self.force_sample = force_sample
        super().__init__(*args, directory=str(SITE), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/data/latest.json":
            return self._send_latest()
        if path.startswith("/data/"):
            return self._send_file(DATA / path.removeprefix("/data/"), within=DATA)
        return super().do_GET()

    def _send_latest(self):
        if self.data_file:
            return self._send_file(self.data_file)
        real = DATA / "latest.json"
        if real.exists() and not self.force_sample:
            return self._send_file(real)
        body = json.dumps(build_sample(datetime.now(UTC))).encode()
        self._send_bytes(body, "application/json")

    def _send_file(self, path: Path, within: Path | None = None):
        path = path.resolve()
        if not path.is_file() or (within and not path.is_relative_to(within.resolve())):
            self.send_error(404)
            return
        ctype = (
            "application/json" if path.suffix == ".json" else self.guess_type(str(path))
        )
        self._send_bytes(path.read_bytes(), ctype)

    def _send_bytes(self, body: bytes, ctype: str):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve site/ locally.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--data", type=Path, help="serve this file as /data/latest.json"
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="serve generated sample data even if data/latest.json exists",
    )
    args = parser.parse_args(argv)

    handler = functools.partial(
        Handler,
        data_file=args.data.resolve() if args.data else None,
        force_sample=args.sample,
    )
    http.server.ThreadingHTTPServer.allow_reuse_address = True
    with http.server.ThreadingHTTPServer((args.host, args.port), handler) as server:
        print(
            f"Serving site/ at http://{args.host}:{server.server_address[1]}/",
            flush=True,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
