"""Lever postings API.

Docs: https://github.com/lever/postings-api
Note that ``categories.location`` is a single string, with every location in
``categories.allLocations``. (The original app treated it as a list of
objects, which raised on every posting.)
"""

from __future__ import annotations

from typing import Any

from job_radar.http import HttpClient
from job_radar.models import Job
from job_radar.sources.base import looks_remote, require_list, skip, text_field
from job_radar.text import html_to_text, parse_epoch_ms

SOURCE = "lever"
URL = "https://api.lever.co/v0/postings/{board}"


def fetch(client: HttpClient, company: str, board: str) -> list[Job]:
    payload = client.get_json(URL.format(board=board), params={"mode": "json"})
    return parse(payload, company, board)


def parse(payload: Any, company: str, board: str) -> list[Job]:
    jobs: list[Job] = []
    for item in require_list(payload, "the response"):
        if not isinstance(item, dict):
            skip(SOURCE, board, "not an object")
            continue
        title = text_field(item, "text")
        url = text_field(item, "hostedUrl")
        job_id = text_field(item, "id")
        if not title or not url or not job_id:
            skip(SOURCE, board, "missing id, text or hostedUrl")
            continue
        categories = item.get("categories") if isinstance(item.get("categories"), dict) else {}
        locations = _locations(categories)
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
                remote=workplace.lower() == "remote" or looks_remote(*locations),
                description=_description(item),
                posted_at=parse_epoch_ms(item.get("createdAt")),
            )
        )
    return jobs


def _locations(categories: dict[str, Any]) -> tuple[str, ...]:
    all_locations = categories.get("allLocations")
    if isinstance(all_locations, list):
        found = [loc.strip() for loc in all_locations if isinstance(loc, str) and loc.strip()]
        if found:
            return tuple(found)
    single = text_field(categories, "location")
    return (single,) if single else ()


def _description(item: dict[str, Any]) -> str:
    parts = [text_field(item, "descriptionPlain") or html_to_text(item.get("description"))]
    for section in item.get("lists") or []:
        if isinstance(section, dict):
            parts.append(text_field(section, "text"))
            parts.append(html_to_text(section.get("content")))
    parts.append(text_field(item, "additionalPlain") or html_to_text(item.get("additional")))
    return " ".join(p for p in parts if p)
