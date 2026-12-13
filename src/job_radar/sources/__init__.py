"""One module per applicant tracking system (ATS).

Each module has a pure ``parse(payload, company, board)`` function, which the
contract tests exercise against saved responses, and a ``fetch`` function that
does the HTTP call and hands the payload to ``parse``.
"""

from __future__ import annotations

from collections.abc import Callable

from job_radar.config import CompanyConfig
from job_radar.http import HttpClient
from job_radar.models import Job
from job_radar.sources import ashby, greenhouse, hackernews, lever
from job_radar.sources.base import SchemaError

Fetcher = Callable[[HttpClient, str, str], list[Job]]

FETCHERS: dict[str, Fetcher] = {
    "greenhouse": greenhouse.fetch,
    "lever": lever.fetch,
    "ashby": ashby.fetch,
}


def fetch_company(client: HttpClient, company: CompanyConfig) -> list[Job]:
    return FETCHERS[company.ats](client, company.name, company.board)


__all__ = ["FETCHERS", "SchemaError", "fetch_company", "hackernews"]
