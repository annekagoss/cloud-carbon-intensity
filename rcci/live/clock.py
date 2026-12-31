"""Time helpers that also work on Python 3.9, the version Apple ships on Macs.

``datetime.UTC``, and reading a trailing "Z", need Python 3.11.
"""

from __future__ import annotations

from datetime import datetime, timezone

UTC = timezone.utc  # noqa: UP017


def parse_time(text: str) -> datetime:
    """An ISO 8601 time. "Z" means UTC."""
    return datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
