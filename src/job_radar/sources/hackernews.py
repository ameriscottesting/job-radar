"""Hacker News "Ask HN: Who is hiring?" threads, via the public HN Algolia API.

Docs: https://hn.algolia.com/api
Every month the ``whoishiring`` account posts the thread, and each top-level
comment is one company's job post. By convention a post starts with a line of
``|``-separated fields, e.g.::

    Acme (YC W24) | Senior QA Engineer | Remote (LATAM) | Full-time | $90k-$120k

but the order of those fields varies from post to post, so each one is
classified by what it looks like rather than by where it sits.
"""

from __future__ import annotations

import re
from typing import Any

from job_radar.http import HttpClient
from job_radar.models import Job
from job_radar.sources.base import SchemaError, require_list, skip, text_field
from job_radar.text import html_to_text, parse_iso

SOURCE = "hackernews"
BOARD = "whoishiring"
SEARCH_URL = "https://hn.algolia.com/api/v1/search_by_date"
ITEM_URL = "https://hn.algolia.com/api/v1/items/{id}"
POST_URL = "https://news.ycombinator.com/item?id={id}"
THREAD_PREFIX = "ask hn: who is hiring?"
MULTIPLE_ROLES = "Multiple roles"

_HEADER_END = re.compile(r"<p>|\n", re.IGNORECASE)
_SEEKING_WORK = re.compile(r"^\s*(seeking work|seeking freelancer|freelancer)\b", re.IGNORECASE)
_URL = re.compile(
    r"https?://|www\.|^[\w-]+(\.[\w-]+)*\.(com|io|ai|co|dev|app|org|net)(/\S*)?$", re.IGNORECASE
)
_MONEY = re.compile(r"[$€£¥]|\b\d+(\.\d+)?\s?[kKmM]\b")
_PAY_WORDS = re.compile(r"\b(salar(y|ies)|equity|compensation|ote|bonus)\b", re.IGNORECASE)
_EMPLOYMENT = re.compile(
    r"^(full[\s-]?time|part[\s-]?time|contract(or)?|freelance|permanent|internships?|interns?)\b",
    re.IGNORECASE,
)
_STRONG_ROLE = re.compile(
    r"\b(engineers?|developers?|programmers?|architects?|managers?|designers?|scientists?|"
    r"analysts?|researchers?|qa|sdets?|testers?|sre|devops|cto)\b",
    re.IGNORECASE,
)
_IS_HIRING = re.compile(r"^(.*?)\s+is\s+hiring\b[\s:,-]*(.*)$", re.IGNORECASE)
_ROLE = re.compile(
    r"\b(engineers?|developers?|programmers?|architects?|managers?|designers?|scientists?|"
    r"analysts?|researchers?|leads?|heads?\s+of|directors?|vp|cto|founding|sre|devops|qa|"
    r"sdets?|testers?|testing|quality|specialists?|administrators?|consultants?|writers?|"
    r"recruiters?|roles?|positions?|interns?|hiring|staff|principal|senior|junior|"
    r"product|marketing|sales|support|operations|ops|accountant|counsel)\b",
    re.IGNORECASE,
)
_REMOTE = re.compile(r"\bremote\b", re.IGNORECASE)
_NOT_REMOTE = re.compile(r"\b(no|not|non)[\s-]+remote\b", re.IGNORECASE)


def fetch(client: HttpClient) -> list[Job]:
    search = client.get_json(
        SEARCH_URL, params={"tags": "story,author_whoishiring", "hitsPerPage": "10"}
    )
    thread_id = latest_thread_id(search)
    return parse_thread(client.get_json(ITEM_URL.format(id=thread_id)))


def latest_thread_id(payload: Any) -> str:
    """The newest 'Who is hiring?' thread (the account also posts two others each month)."""
    if not isinstance(payload, dict) or "hits" not in payload:
        raise SchemaError("expected an object with a 'hits' list")
    hits = [h for h in require_list(payload["hits"], "'hits'") if isinstance(h, dict)]
    threads = [h for h in hits if text_field(h, "title").lower().startswith(THREAD_PREFIX)]
    if not threads:
        raise SchemaError("no 'Ask HN: Who is hiring?' thread in the search results")
    newest = max(threads, key=lambda h: text_field(h, "created_at"))
    thread_id = newest.get("objectID")
    if not thread_id:
        raise SchemaError("thread has no objectID")
    return str(thread_id)


def parse_thread(payload: Any) -> list[Job]:
    if not isinstance(payload, dict) or "children" not in payload:
        raise SchemaError("expected an item with a 'children' list")
    jobs: list[Job] = []
    for item in require_list(payload["children"], "'children'"):
        job = parse_post(item) if isinstance(item, dict) else None
        if job is not None:
            jobs.append(job)
    return jobs


def parse_post(item: dict[str, Any]) -> Job | None:
    raw = item.get("text")
    post_id = item.get("id")
    if not isinstance(raw, str) or not raw.strip() or not item.get("author") or not post_id:
        skip(SOURCE, BOARD, "deleted or empty post")
        return None

    header_html, _, body_html = _split_header(raw)
    header = html_to_text(header_html).strip(" *")
    segments = [s.strip(" *") for s in header.split("|")]
    segments = [s for s in segments if s]
    if len(segments) < 2 or _SEEKING_WORK.match(segments[0]):
        skip(SOURCE, BOARD, "not in 'Company | Role | ...' form")
        return None

    company, rest = segments[0], segments[1:]
    hiring = _IS_HIRING.match(company)  # "Acme is hiring: QA Engineers"
    if hiring and hiring.group(1):
        company = hiring.group(1)
        if hiring.group(2):
            rest.insert(0, hiring.group(2))
    roles: list[str] = []
    locations: list[str] = []
    salary: list[str] = []
    for segment in rest:
        kind = classify(segment)
        if kind == "role":
            roles.append(segment)
        elif kind == "location":
            locations.append(segment)
        elif kind == "salary":
            salary.append(segment)

    roles_in_body = not roles or all(r.lower() == MULTIPLE_ROLES.lower() for r in roles)
    title = MULTIPLE_ROLES if roles_in_body else " | ".join(roles)
    return Job(
        source=SOURCE,
        company=company,
        board=BOARD,
        job_id=str(post_id),
        title=title,
        url=POST_URL.format(id=post_id),
        locations=tuple(locations),
        remote=is_remote(header),
        description=html_to_text(body_html),
        posted_at=parse_iso(item.get("created_at")),
        salary=" | ".join(salary) or None,
        roles_in_description=roles_in_body,
    )


def classify(segment: str) -> str:
    """Guess what one '|'-separated header field is."""
    if _URL.search(segment):
        return "url"
    if _EMPLOYMENT.match(segment.strip()):
        return "employment"
    if (_MONEY.search(segment) or _PAY_WORDS.search(segment)) and not _STRONG_ROLE.search(segment):
        return "salary"
    if _REMOTE.search(segment) or re.search(
        r"\b(onsite|on-site|hybrid|in[\s-]person)\b", segment, re.IGNORECASE
    ):
        return "location"
    if _ROLE.search(segment):
        return "role"
    return "location"  # "Berlin", "NYC", "Canada, US"


def is_remote(header: str) -> bool:
    return bool(_REMOTE.search(header)) and not _NOT_REMOTE.search(header)


def _split_header(raw: str) -> tuple[str, str, str]:
    match = _HEADER_END.search(raw)
    if not match:
        return raw, "", ""
    return raw[: match.start()], match.group(0), raw[match.end() :]
