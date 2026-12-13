"""Small text helpers: HTML to plain text, accent folding, date parsing."""

from __future__ import annotations

import html
import re
import unicodedata
from datetime import UTC, datetime

_SCRIPT_STYLE = re.compile(r"<(script|style)\b[^>]*>.*?</\1\s*>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")
_WHITESPACE = re.compile(r"\s+")


def html_to_text(raw: str | None) -> str:
    """Turn an HTML fragment into readable plain text.

    Greenhouse sends its HTML entity-escaped (``&lt;p&gt;``), so the text is
    unescaped *before* tags are stripped, then again afterwards for entities
    that were inside the markup (``&amp;nbsp;`` -> ``&nbsp;`` -> space).
    """
    if not raw:
        return ""
    text = html.unescape(raw)
    text = _SCRIPT_STYLE.sub(" ", text)
    text = _TAG.sub(" ", text)
    text = html.unescape(text).replace("\xa0", " ")
    return _WHITESPACE.sub(" ", text).strip()


def fold(text: str) -> str:
    """Lower-case and strip accents so 'Bogotá' and 'bogota' compare equal."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.casefold()


def parse_iso(value: str | None) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def parse_epoch_ms(value: int | float | None) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(value / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None
