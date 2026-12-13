"""Core data types shared across the pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Job:
    """One job posting, normalised to the same shape whatever board it came from."""

    source: str  # "greenhouse" | "lever" | "ashby"
    company: str
    board: str  # the company's board token / slug on that ATS
    job_id: str  # the provider's own id for the posting
    title: str
    url: str
    locations: tuple[str, ...] = ()
    remote: bool = False
    description: str = ""  # plain text, HTML already stripped
    posted_at: datetime | None = None
    salary: str | None = None
    # True when the posting lists its roles in the body rather than the title,
    # as many Hacker News posts do ("Acme | Multiple roles | Remote").
    roles_in_description: bool = False

    @property
    def uid(self) -> str:
        """Stable identity used to remember which jobs have already been seen."""
        return f"{self.source}:{self.board}:{self.job_id}"

    @property
    def location_label(self) -> str:
        label = "; ".join(self.locations) if self.locations else "Location not listed"
        if self.remote and "remote" not in label.lower():
            label = f"Remote ({label})" if self.locations else "Remote"
        return label


@dataclass(frozen=True)
class ScoredJob:
    job: Job
    score: float
    title_tier: str | None
    reasons: tuple[str, ...] = ()
    is_new: bool = False


@dataclass
class SourceReport:
    """What happened when one company's board was fetched."""

    company: str
    ats: str
    board: str
    fetched: int = 0
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    @property
    def status(self) -> str:
        if self.error:
            return "failed"
        if self.fetched == 0:
            return "empty"  # suspicious: a real board rarely has zero openings
        return "ok"


@dataclass
class RunResult:
    jobs: list[ScoredJob] = field(default_factory=list)
    sources: list[SourceReport] = field(default_factory=list)
    fetched_total: int = 0
    excluded_total: int = 0
    below_threshold_total: int = 0

    @property
    def new_jobs(self) -> list[ScoredJob]:
        return [j for j in self.jobs if j.is_new]

    @property
    def failed_sources(self) -> list[SourceReport]:
        return [s for s in self.sources if s.status != "ok"]

    @property
    def all_sources_failed(self) -> bool:
        return bool(self.sources) and all(not s.ok for s in self.sources)
