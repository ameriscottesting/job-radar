"""Collapsing duplicate postings.

Large companies often publish the same role once per city. Those are merged
into a single job that lists every location, keeping the posting with the
fullest description as the one to link to.
"""

from __future__ import annotations

import re
from dataclasses import replace

from job_radar.models import Job
from job_radar.text import fold

_NON_WORD = re.compile(r"[^\w]+")


def dedupe_key(job: Job) -> tuple[str, str]:
    title = _NON_WORD.sub(" ", fold(job.title)).strip()
    return (fold(job.company).strip(), title)


def dedupe(jobs: list[Job]) -> list[Job]:
    groups: dict[tuple[str, str], list[Job]] = {}
    for job in jobs:
        groups.setdefault(dedupe_key(job), []).append(job)

    merged: list[Job] = []
    for group in groups.values():  # dicts keep insertion order, so output is stable
        if len(group) == 1:
            merged.append(group[0])
            continue
        best = max(group, key=lambda j: len(j.description))  # first wins a tie
        locations: list[str] = []
        for job in group:
            for loc in job.locations:
                if loc not in locations:
                    locations.append(loc)
        merged.append(
            replace(
                best,
                locations=tuple(locations),
                remote=any(j.remote for j in group),
                salary=best.salary or next((j.salary for j in group if j.salary), None),
            )
        )
    return merged
