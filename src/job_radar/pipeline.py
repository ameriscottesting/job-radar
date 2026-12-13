"""The end-to-end run: fetch -> exclude -> de-duplicate -> score -> mark new."""

from __future__ import annotations

import logging
from datetime import date

from job_radar.config import Config
from job_radar.dedupe import dedupe
from job_radar.http import FetchError, HttpClient
from job_radar.models import Job, RunResult, ScoredJob, SourceReport
from job_radar.scoring import Scorer
from job_radar.sources import SchemaError, fetch_company, hackernews
from job_radar.state import SeenStore

log = logging.getLogger(__name__)


def run(config: Config, client: HttpClient, seen: SeenStore, today: date) -> RunResult:
    result = RunResult()
    fetched: list[Job] = []

    tasks = [
        (
            SourceReport(company=c.name, ats=c.ats, board=c.board),
            lambda c=c: fetch_company(client, c),
        )
        for c in config.companies
    ]
    if config.hackernews:
        tasks.append(
            (
                SourceReport(
                    company="Hacker News: Who is hiring?", ats="hackernews", board=hackernews.BOARD
                ),
                lambda: hackernews.fetch(client),
            )
        )

    for report, fetch in tasks:
        try:
            jobs = fetch()
        except SchemaError as exc:
            report.error = f"unexpected response format: {exc}"
        except FetchError as exc:
            report.error = str(exc)
        except Exception as exc:  # one broken board must not sink the whole run
            log.exception("unexpected failure fetching %s", report.company)
            report.error = f"unexpected error: {exc.__class__.__name__}"
        else:
            report.fetched = len(jobs)
            fetched.extend(jobs)
        result.sources.append(report)
        # Counts only: job titles never go to the log, which is public on a public repo.
        log.info("%s (%s): %s, %d jobs", report.company, report.ats, report.status, report.fetched)

    result.fetched_total = len(fetched)
    scorer = Scorer(config)

    kept: list[Job] = []
    for job in fetched:
        if scorer.exclusion_reason(job):
            result.excluded_total += 1
        else:
            kept.append(job)

    scored: list[ScoredJob] = []
    for job in dedupe(kept):
        score = scorer.score(job)
        if config.require_title_match and score.title_tier is None:
            result.below_threshold_total += 1
            continue
        if score.value < config.min_score:
            result.below_threshold_total += 1
            continue
        scored.append(ScoredJob(job, score.value, score.title_tier, score.reasons))

    new_uids = seen.record([s.job.uid for s in scored], today)
    result.jobs = sorted(
        (
            ScoredJob(s.job, s.score, s.title_tier, s.reasons, is_new=s.job.uid in new_uids)
            for s in scored
        ),
        key=lambda s: (-s.score, s.job.company.lower(), s.job.title.lower()),
    )
    return result
