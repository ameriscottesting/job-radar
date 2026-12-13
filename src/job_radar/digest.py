"""Rendering a run as a Markdown file and an HTML email."""

from __future__ import annotations

import html
from datetime import date

from job_radar.models import RunResult, ScoredJob, SourceReport


def subject(result: RunResult, today: date) -> str:
    new = len(result.new_jobs)
    problems = len(result.failed_sources)
    text = f"Job radar {today.isoformat()}: {new} new, {len(result.jobs)} matching"
    if problems:
        text += f" ({problems} source{'s' if problems != 1 else ''} need attention)"
    return text


def _split(result: RunResult, limit: int) -> tuple[list[ScoredJob], list[ScoredJob]]:
    new = result.new_jobs[:limit]
    rest = [j for j in result.jobs if not j.is_new][: max(limit - len(new), 0)]
    return new, rest


def render_markdown(result: RunResult, today: date, limit: int = 25) -> str:
    new, rest = _split(result, limit)
    lines = [f"# {subject(result, today)}", ""]
    lines += [
        f"- Fetched **{result.fetched_total}** postings from {len(result.sources)} boards",
        f"- Excluded by your filters: {result.excluded_total}; "
        f"not relevant enough: {result.below_threshold_total}",
        f"- Matching: **{len(result.jobs)}**, of which **{len(result.new_jobs)}** are new",
        "",
    ]
    if result.failed_sources:
        lines += ["## ⚠️ Boards that need attention", ""]
        lines += [f"- {_source_line(s)}" for s in result.failed_sources]
        lines.append("")
    lines += ["## New since last run", ""]
    lines += [_md_job(j) for j in new] if new else ["_Nothing new today._", ""]
    if rest:
        lines += ["## Still open", ""]
        lines += [_md_job(j) for j in rest]
    hidden = len(result.jobs) - len(new) - len(rest)
    if hidden > 0:
        lines += [f"_…and {hidden} more matching jobs not shown._", ""]
    return "\n".join(lines).rstrip() + "\n"


def _md_job(item: ScoredJob) -> str:
    job = item.job
    title = job.title.replace("[", "(").replace("]", ")")
    parts = [f"### [{title}]({job.url})", f"- **{job.company}** · {job.location_label}"]
    if job.salary:
        parts[-1] += f" · {job.salary}"
    parts.append(f"- Score {item.score:g} — {'; '.join(item.reasons)}")
    return "\n".join(parts) + "\n"


def render_html(result: RunResult, today: date, limit: int = 25) -> str:
    """HTML email body. Everything from the job boards is escaped."""
    new, rest = _split(result, limit)
    e = html.escape
    out = [
        '<!doctype html><html><body style="font-family:Arial,sans-serif;max-width:680px">',
        f"<h2>{e(subject(result, today))}</h2>",
        f"<p>{result.fetched_total} postings fetched from {len(result.sources)} boards · "
        f"{len(result.jobs)} matching · {len(result.new_jobs)} new</p>",
    ]
    if result.failed_sources:
        out.append("<h3>⚠️ Boards that need attention</h3><ul>")
        out += [f"<li>{e(_source_line(s))}</li>" for s in result.failed_sources]
        out.append("</ul>")
    out.append("<h3>New since last run</h3>")
    out += [_html_job(j) for j in new] if new else ["<p><i>Nothing new today.</i></p>"]
    if rest:
        out.append("<h3>Still open</h3>")
        out += [_html_job(j) for j in rest]
    out.append("</body></html>")
    return "\n".join(out)


def _html_job(item: ScoredJob) -> str:
    e = html.escape
    job = item.job
    meta = f"{e(job.company)} · {e(job.location_label)}"
    if job.salary:
        meta += f" · {e(job.salary)}"
    href = e(job.url, quote=True) if job.url.startswith(("https://", "http://")) else "#"
    return (
        f'<p><a href="{href}"><b>{e(job.title)}</b></a><br>{meta}<br>'
        f"<small>Score {item.score:g} — {e('; '.join(item.reasons))}</small></p>"
    )


def _source_line(source: SourceReport) -> str:
    if source.status == "empty":
        detail = "returned 0 jobs (check the board name is still right)"
    else:
        detail = source.error or "unknown problem"
    return f"{source.company} ({source.ats}/{source.board}): {detail}"
