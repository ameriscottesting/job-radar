"""HTTP access, kept behind a tiny interface so tests never touch the network."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any, ClassVar, Protocol
from urllib.parse import urlparse

import requests

log = logging.getLogger(__name__)

USER_AGENT = "job-radar/1.0 (+https://github.com/)"


class FetchError(RuntimeError):
    """A board could not be fetched or did not return JSON."""


class HttpClient(Protocol):
    def get_json(self, url: str, params: dict[str, str] | None = None) -> Any: ...

    def get_text(self, url: str) -> str: ...


class RequestsClient:
    """Real client: timeouts, a couple of retries on transient failures."""

    RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})

    def __init__(
        self,
        timeout: float = 20.0,
        retries: int = 2,
        backoff: float = 1.5,
        session: requests.Session | None = None,
        sleep=time.sleep,
    ):
        self.timeout = timeout
        self.retries = retries
        self.backoff = backoff
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", USER_AGENT)
        self._sleep = sleep

    def get_json(self, url: str, params: dict[str, str] | None = None) -> Any:
        response = self._get(url, params)
        try:
            return response.json()
        except ValueError as exc:
            raise FetchError(f"{url} did not return JSON") from exc

    def get_text(self, url: str) -> str:
        """A web page's HTML, used to spot which job board a careers page embeds."""
        return self._get(url, None).text

    def _get(self, url: str, params: dict[str, str] | None):
        last_error = "unknown error"
        for attempt in range(self.retries + 1):
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
            except requests.RequestException as exc:
                last_error = f"network error: {exc.__class__.__name__}"
            else:
                if response.status_code == 200:
                    return response
                last_error = f"HTTP {response.status_code}"
                if response.status_code not in self.RETRY_STATUSES:
                    break
            if attempt < self.retries:
                self._sleep(self.backoff * (attempt + 1))
        raise FetchError(f"{url}: {last_error}")


class FixtureClient:
    """Serves saved responses from disk, for tests and the offline demo.

    A request for ``https://<host>/.../<board>`` is answered from
    ``<dir>/<ats>_<board>.json``, where ``<ats>`` is worked out from the host.
    """

    HOSTS: ClassVar[dict[str, str]] = {
        "boards-api.greenhouse.io": "greenhouse",
        "api.lever.co": "lever",
        "api.ashbyhq.com": "ashby",
        "hn.algolia.com": "hackernews",
    }

    def __init__(self, directory: str | Path):
        self.directory = Path(directory)
        self.requests: list[tuple[str, dict[str, str] | None]] = []

    def get_json(self, url: str, params: dict[str, str] | None = None) -> Any:
        self.requests.append((url, params))
        parsed = urlparse(url)
        ats = self.HOSTS.get(parsed.hostname or "")
        if ats is None:
            raise FetchError(f"no fixture host mapping for {url}")
        parts = [p for p in parsed.path.split("/") if p]
        if ats == "greenhouse":
            board = parts[-2]  # .../boards/<board>/jobs
        elif ats == "hackernews":
            board = "search" if parts[-1] == "search_by_date" else f"item_{parts[-1]}"
        else:
            board = parts[-1]
        path = self.directory / f"{ats}_{board}.json"
        if not path.exists():
            raise FetchError(f"{url}: HTTP 404")
        return json.loads(path.read_text(encoding="utf-8"))
