"""Whole-word, case- and accent-insensitive term matching.

The obvious approach, ``term.lower() in text.lower()``, is what caused the
false positives in the original app: "AI" matched "email", "Java" matched
"JavaScript" and "Development Manager" matched "Partner Development Manager".
Here a term only matches when it is not glued to other letters or digits.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from job_radar.text import fold


def compile_term(term: str) -> re.Pattern[str]:
    words = fold(term).split()
    if not words:
        raise ValueError("search terms cannot be blank")
    body = r"\s+".join(re.escape(word) for word in words)
    # (?<!\w) / (?!\w) instead of \b so that terms starting or ending in a
    # symbol, like "C++" or "C#", still match.
    return re.compile(rf"(?<!\w){body}(?!\w)")


class TermMatcher:
    """Matches a fixed list of terms against text, remembering original spelling."""

    def __init__(self, terms: Iterable[str]):
        self._patterns: list[tuple[str, re.Pattern[str]]] = []
        seen: set[str] = set()
        for term in terms:
            key = fold(term).strip()
            if key in seen:
                continue
            seen.add(key)
            self._patterns.append((term.strip(), compile_term(term)))

    def __len__(self) -> int:
        return len(self._patterns)

    def find(self, text: str) -> list[str]:
        """Every configured term found in ``text``, in configuration order."""
        if not text:
            return []
        folded = fold(text)
        return [term for term, pattern in self._patterns if pattern.search(folded)]

    def first(self, text: str) -> str | None:
        found = self.find(text)
        return found[0] if found else None

    def matches(self, text: str) -> bool:
        return self.first(text) is not None
