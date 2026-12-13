"""Command line entry point: ``job-radar run`` and ``job-radar check-config``."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import date
from pathlib import Path

from job_radar import digest, notify, pipeline
from job_radar.config import Config, ConfigError, load_config, parse_config
from job_radar.http import FixtureClient, HttpClient, RequestsClient
from job_radar.state import SeenStore

log = logging.getLogger("job_radar")

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_ALL_SOURCES_FAILED = 2
CONFIG_ENV = "JOB_RADAR_CONFIG"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="job-radar", description="Daily job board digest")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="fetch, score and write the digest")
    _config_arg(run)
    run.add_argument("--state", default=".job-radar/seen.json", help="seen-jobs file")
    run.add_argument("--out", default="out", help="folder for digest.md, digest.html, jobs.json")
    run.add_argument("--email", action="store_true", help="email the digest (SMTP_* env vars)")
    run.add_argument("--fixtures", help="serve boards from saved JSON files instead of the web")
    run.add_argument("--today", type=date.fromisoformat, help=argparse.SUPPRESS)

    check = sub.add_parser("check-config", help="validate a config file and exit")
    _config_arg(check)
    return parser


def _config_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--config",
        help=f"path to the YAML config (default: the {CONFIG_ENV} environment variable)",
    )


def _read_config(path: str | None, env: Mapping[str, str]) -> Config:
    if path:
        return load_config(path)
    if env.get(CONFIG_ENV):
        return parse_config(env[CONFIG_ENV])
    raise ConfigError(f"pass --config or set the {CONFIG_ENV} environment variable")


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] = os.environ,
    client: HttpClient | None = None,
    sender=notify.send,
) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        config = _read_config(args.config, env)
    except ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.command == "check-config":
        print(f"Config OK: {len(config.companies)} boards, {len(config.titles_high)} top titles")
        return EXIT_OK

    email_settings = None
    if args.email:
        try:  # fail before spending a minute fetching boards
            email_settings = notify.EmailSettings.from_env(env)
        except notify.EmailConfigError as exc:
            print(f"Email error: {exc}", file=sys.stderr)
            return EXIT_USAGE

    if client is None:
        client = FixtureClient(args.fixtures) if args.fixtures else RequestsClient()
    today = args.today or date.today()
    seen = SeenStore(args.state)

    result = pipeline.run(config, client, seen, today)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    subject = digest.subject(result, today)
    markdown = digest.render_markdown(result, today, config.max_digest_jobs)
    html_body = digest.render_html(result, today, config.max_digest_jobs)
    (out / "digest.md").write_text(markdown, encoding="utf-8")
    (out / "digest.html").write_text(html_body, encoding="utf-8")
    (out / "jobs.json").write_text(_jobs_json(result), encoding="utf-8")

    if result.all_sources_failed:
        # Don't record "seen" state or send an empty email: something is broken.
        log.error("every board failed; see %s", out / "digest.md")
        return EXIT_ALL_SOURCES_FAILED

    seen.save()
    log.info("%s", subject)

    if email_settings:
        sender(email_settings, subject, markdown, html_body)
        log.info("digest emailed")
    return EXIT_OK


def _jobs_json(result) -> str:
    rows = []
    for item in result.jobs:
        row = asdict(item.job)
        row["posted_at"] = item.job.posted_at.isoformat() if item.job.posted_at else None
        row.update(
            uid=item.job.uid,
            score=item.score,
            tier=item.title_tier,
            reasons=list(item.reasons),
            is_new=item.is_new,
        )
        rows.append(row)
    return json.dumps(rows, indent=2, ensure_ascii=False)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
