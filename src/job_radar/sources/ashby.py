"""Ashby public job posting API.

Docs: https://developers.ashbyhq.com/docs/public-job-posting-api
The board name is the slug in the careers URL: jobs.ashbyhq.com/<board>.
"""

from __future__ import annotations

from typing import Any

from job_radar.http import HttpClient
from job_radar.models import Job
from job_radar.sources.base import SchemaError, looks_remote, require_list, skip, text_field
from job_radar.text import html_to_text, parse_iso

SOURCE = "ashby"
URL = "https://api.ashbyhq.com/posting-api/job-board/{board}"


def fetch(client: HttpClient, company: str, board: str) -> list[Job]:
    payload = client.get_json(URL.format(board=board), params={"includeCompensation": "true"})
    return parse(payload, company, board)


def parse(payload: Any, company: str, board: str) -> list[Job]:
    if not isinstance(payload, dict) or "jobs" not in payload:
        raise SchemaError("expected an object with a 'jobs' list")
    jobs: list[Job] = []
    for item in require_list(payload["jobs"], "'jobs'"):
        if not isinstance(item, dict):
            skip(SOURCE, board, "not an object")
            continue
        if item.get("isListed") is False:
            skip(SOURCE, board, "unlisted posting")
            continue
        title = text_field(item, "title")
        url = text_field(item, "jobUrl")
        job_id = text_field(item, "id") or url  # fall back to the URL as identity
        if not title or not url:
            skip(SOURCE, board, "missing title or jobUrl")
            continue
        locations = _locations(item)
        workplace = text_field(item, "workplaceType")
        jobs.append(
            Job(
                source=SOURCE,
                company=company,
                board=board,
                job_id=job_id,
                title=title,
                url=url,
                locations=locations,
                remote=item.get("isRemote") is True
                or workplace.lower() == "remote"
                or looks_remote(*locations),
                description=text_field(item, "descriptionPlain")
                or html_to_text(item.get("descriptionHtml")),
                posted_at=parse_iso(item.get("publishedAt")),
                salary=_salary(item),
            )
        )
    return jobs


def _locations(item: dict[str, Any]) -> tuple[str, ...]:
    found: list[str] = []
    primary = text_field(item, "location")
    if primary:
        found.append(primary)
    for extra in item.get("secondaryLocations") or []:
        name = text_field(extra, "location") if isinstance(extra, dict) else ""
        if name and name not in found:
            found.append(name)
    return tuple(found)


def _salary(item: dict[str, Any]) -> str | None:
    compensation = item.get("compensation")
    if not isinstance(compensation, dict):
        return None
    for key in ("compensationTierSummary", "scrapeableCompensationSalarySummary"):
        value = text_field(compensation, key)
        if value:
            return value
    return None
