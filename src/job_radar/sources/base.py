"""Helpers shared by the ATS parsers."""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger(__name__)


class SchemaError(ValueError):
    """The board answered, but not in the shape this parser expects.

    This is the failure that matters most: it means the ATS changed its API,
    and without this error the app would quietly report zero jobs.
    """


def require_list(value: Any, what: str) -> list[Any]:
    if not isinstance(value, list):
        raise SchemaError(f"expected {what} to be a list, got {type(value).__name__}")
    return value


def text_field(item: dict[str, Any], key: str) -> str:
    value = item.get(key)
    return value.strip() if isinstance(value, str) else ""


def looks_remote(*texts: str) -> bool:
    return any("remote" in t.lower() for t in texts if t)


def skip(source: str, board: str, reason: str) -> None:
    log.debug("%s/%s: skipping a posting (%s)", source, board, reason)
