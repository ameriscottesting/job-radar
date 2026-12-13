"""Remembering which jobs have been seen, so the digest can lead with new ones."""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path

log = logging.getLogger(__name__)


class SeenStore:
    """A small JSON file mapping job uid -> first and last date it was seen.

    Entries not seen for ``retention_days`` are dropped, so a role that is
    taken down and reposted months later shows up as new again.
    """

    def __init__(self, path: str | Path | None, retention_days: int = 60):
        self.path = Path(path) if path else None
        self.retention_days = retention_days
        self._entries: dict[str, dict[str, str]] = {}
        self._load()

    def __contains__(self, uid: str) -> bool:
        return uid in self._entries

    def __len__(self) -> int:
        return len(self._entries)

    def _load(self) -> None:
        if not self.path or not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("top level is not an object")
            self._entries = {
                uid: entry
                for uid, entry in data.items()
                if isinstance(entry, dict)
                and _is_date(entry.get("first_seen"))
                and _is_date(entry.get("last_seen"))
            }
        except (OSError, ValueError) as exc:
            # A corrupt state file must never stop the digest; worst case,
            # everything is reported as new once.
            log.warning("ignoring unreadable seen-jobs file %s: %s", self.path, exc)
            self._entries = {}

    def record(self, uids: list[str], today: date) -> set[str]:
        """Mark these uids as seen today and return the ones never seen before."""
        stamp = today.isoformat()
        new: set[str] = set()
        for uid in uids:
            entry = self._entries.get(uid)
            if entry is None:
                new.add(uid)
                self._entries[uid] = {"first_seen": stamp, "last_seen": stamp}
            else:
                entry["last_seen"] = stamp
        cutoff = (today - timedelta(days=self.retention_days)).isoformat()
        self._entries = {u: e for u, e in self._entries.items() if e["last_seen"] >= cutoff}
        return new

    def save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self._entries, indent=1, sort_keys=True), encoding="utf-8")
        tmp.replace(self.path)  # atomic, so a crash mid-write can't corrupt the file


def _is_date(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True
