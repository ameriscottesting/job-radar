"""Filtering and scoring jobs against the search configuration."""

from __future__ import annotations

from dataclasses import dataclass

from job_radar.config import Config
from job_radar.matching import TermMatcher
from job_radar.models import Job


@dataclass(frozen=True)
class Score:
    value: float
    title_tier: str | None
    reasons: tuple[str, ...]


class Scorer:
    def __init__(self, config: Config):
        self.config = config
        self.weights = config.weights
        self.tiers = (
            ("high", TermMatcher(config.titles_high), self.weights.title_high),
            ("medium", TermMatcher(config.titles_medium), self.weights.title_medium),
            ("low", TermMatcher(config.titles_low), self.weights.title_low),
        )
        self.skills = TermMatcher(config.skills)
        self.locations = TermMatcher(config.preferred_locations)
        self.exclude_title = TermMatcher(config.exclude_title)
        self.exclude_text = TermMatcher(config.exclude_text)

    def exclusion_reason(self, job: Job) -> str | None:
        """Why this job should be dropped, or None to keep it."""
        hit = self.exclude_title.first(job.title)
        if hit:
            return f"title contains '{hit}'"
        hit = self.exclude_text.first(f"{job.title} {job.description}")
        if hit:
            return f"posting mentions '{hit}'"
        return None

    def score(self, job: Job) -> Score:
        total = 0.0
        reasons: list[str] = []

        # Only the best title tier counts, so a title listed in two tiers
        # cannot be double-counted.
        tier_name: str | None = None
        places = [("title", job.title)]
        if job.roles_in_description:  # e.g. "Acme | Multiple roles | Remote"
            places.append(("post", job.description))
        for where, text in places:
            for name, matcher, weight in self.tiers:
                hit = matcher.first(text)
                if hit:
                    tier_name = name
                    total += weight
                    verb = "title matches" if where == "title" else "post mentions"
                    reasons.append(f"{verb} '{hit}' ({name})")
                    break
            if tier_name:
                break

        skills = self.skills.find(f"{job.title} {job.description}")
        if skills:
            total += min(len(skills) * self.weights.skill, self.weights.skill_cap)
            reasons.append("skills: " + ", ".join(skills))

        place = self.locations.first(" | ".join(job.locations))
        if place:
            total += self.weights.preferred_location
            reasons.append(f"location matches '{place}'")

        if job.remote:
            total += self.weights.remote
            reasons.append("remote")

        return Score(value=round(total, 2), title_tier=tier_name, reasons=tuple(reasons))
