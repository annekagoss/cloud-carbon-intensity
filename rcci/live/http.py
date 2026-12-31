"""Small HTTP helper shared by the live sources."""

from __future__ import annotations

import time
import urllib.error
import urllib.request


class SourceError(RuntimeError):
    """A live source couldn't be reached or returned something unexpected."""


def get(
    url: str, *, headers: dict | None = None, timeout: float = 60, attempts: int = 3
) -> bytes:
    """GET, retried on network trouble, HTTP 429 and server errors."""
    request = urllib.request.Request(url, headers=headers or {})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as err:
            if (err.code != 429 and err.code < 500) or attempt == attempts - 1:
                raise SourceError(f"{url}: HTTP {err.code}") from err
            wait = err.headers.get("Retry-After", "")
            time.sleep(min(int(wait), 30) if wait.isdigit() else 2 * (attempt + 1))
        except OSError as err:
            if attempt == attempts - 1:
                raise SourceError(f"{url}: {err}") from err
            time.sleep(2 * (attempt + 1))
    raise AssertionError("unreachable")
