"""Greenhouse job board API.

Docs: https://developers.greenhouse.io/job-board.html
``content=true`` is required, otherwise the list comes back without any job
descriptions (the bug that left the original app ranking on titles only).
"""

from __future__ import annotations

from typing import Any

from job_radar.http import HttpClient
from job_radar.models import Job
from job_radar.sources.base import SchemaError, looks_remote, require_list, skip, text_field
from job_radar.text import html_to_text, parse_iso

SOURCE = "greenhouse"
URL = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs"


def fetch(client: HttpClient, company: str, board: str) -> list[Job]:
    payload = client.get_json(URL.format(board=board), params={"content": "true"})
    return parse(payload, company, board)


def parse(payload: Any, company: str, board: str) -> list[Job]:
    if not isinstance(payload, dict) or "jobs" not in payload:
        raise SchemaError("expected an object with a 'jobs' list")
    jobs: list[Job] = []
    for item in require_list(payload["jobs"], "'jobs'"):
        if not isinstance(item, dict):
            skip(SOURCE, board, "not an object")
            continue
        title = text_field(item, "title")
        url = text_field(item, "absolute_url")
        job_id = item.get("id")
        if not title or not url or job_id is None:
            skip(SOURCE, board, "missing id, title or url")
            continue
        location = item.get("location") or {}
        location_name = text_field(location, "name") if isinstance(location, dict) else ""
        locations = tuple(part.strip() for part in location_name.split(";") if part.strip())
        jobs.append(
            Job(
                source=SOURCE,
                company=company,
                board=board,
                job_id=str(job_id),
                title=title,
                url=url,
                locations=locations,
                remote=looks_remote(location_name),
                description=html_to_text(item.get("content")),
                posted_at=parse_iso(item.get("first_published") or item.get("updated_at")),
            )
        )
    return jobs
