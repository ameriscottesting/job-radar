"""The whole pipeline, end to end, against saved responses from three boards."""

from datetime import date, timedelta

import pytest

from job_radar import pipeline
from job_radar.http import FetchError
from job_radar.state import SeenStore

TODAY = date(2026, 12, 12)

# Worked out by hand from the fixtures and the test config, so a change in
# ranking behaviour shows up here as a readable diff.
EXPECTED_RANKING = [
    ("Acme", "Senior QA Automation Engineer", 23.0),  # high 10 + 6 skills + LATAM 4 + remote 3
    ("Initech", "Quality Engineer, AI Products", 21.0),  # 10 + 4 skills + Americas 4 + remote 3
    ("Globex", "SDET", 18.0),  # high 10 + 4 skills + Bogotá 4
    ("Globex", "Test Engineer", 10.0),  # medium 6 + SQL 1 + remote 3
    ("Initech", "Software Tester", 2.0),  # low 2
]


@pytest.fixture
def run(config, fixture_client, tmp_path):
    def _run(day=TODAY, cfg=None, client=None):
        seen = SeenStore(tmp_path / "seen.json")
        result = pipeline.run(cfg or config, client or fixture_client, seen, day)
        seen.save()
        return result

    return _run


def test_jobs_are_ranked_as_expected(run):
    result = run()
    assert [(j.job.company, j.job.title, j.score) for j in result.jobs] == EXPECTED_RANKING


def test_run_totals_add_up(run):
    result = run()
    assert result.fetched_total == 11  # 6 Greenhouse + 3 Lever + 2 listed Ashby
    assert result.excluded_total == 3  # Partner…, Account Executive…, US-residency
    assert result.below_threshold_total == 2  # no title match
    assert len(result.jobs) == 5  # the two Acme city postings merged into one


def test_excluded_and_irrelevant_jobs_never_reach_the_digest(run):
    titles = {j.job.title for j in run().jobs}
    assert titles.isdisjoint(
        {
            "Partner Development Manager",
            "Account Executive, LATAM",
            "QA Engineer, Payments",
            "Software Engineer, Email Platform",
            "Marketing Manager",
            "QA Engineer (internal)",
        }
    )


def test_merged_posting_keeps_every_location(run):
    top = run().jobs[0].job
    assert top.locations == ("Remote - LATAM", "New York, NY")
    assert top.job_id == "1001"


def test_everything_is_new_on_the_first_run_and_nothing_on_the_second(run):
    assert all(j.is_new for j in run().jobs)
    assert not any(j.is_new for j in run(day=TODAY + timedelta(days=1)).jobs)


def test_all_sources_report_ok(run):
    result = run()
    assert [(s.company, s.status, s.fetched) for s in result.sources] == [
        ("Acme", "ok", 6),
        ("Globex", "ok", 3),
        ("Initech", "ok", 2),
    ]
    assert result.failed_sources == []


def test_broken_boards_are_reported_and_the_rest_still_work(run, config_with_broken_boards):
    result = run(cfg=config_with_broken_boards)
    assert len(result.jobs) == len(EXPECTED_RANKING)
    problems = {s.company: s.error for s in result.failed_sources}
    assert problems == {
        "Hooli": "unexpected response format: expected an object with a 'jobs' list",
        "Umbrella": "https://api.lever.co/v0/postings/missing: HTTP 404",
    }
    assert not result.all_sources_failed


def test_an_unexpected_crash_in_one_board_is_contained(run, fixture_client):
    class ExplodingOnLever:
        def get_json(self, url, params=None):
            if "lever" in url:
                raise KeyError("boom")
            return fixture_client.get_json(url, params)

    result = run(client=ExplodingOnLever())
    assert {s.company: s.error for s in result.failed_sources} == {
        "Globex": "unexpected error: KeyError"
    }
    assert result.jobs  # Greenhouse and Ashby results still came through


def test_all_sources_failing_is_detected(run):
    class Down:
        def get_json(self, url, params=None):
            raise FetchError(f"{url}: HTTP 503")

    result = run(client=Down())
    assert result.all_sources_failed
    assert result.jobs == []


def test_min_score_filters_low_scoring_jobs(run, config):
    from dataclasses import replace

    result = run(cfg=replace(config, min_score=15))
    assert [j.score for j in result.jobs] == [23.0, 21.0, 18.0]


class TestWithHackerNews:
    @pytest.fixture
    def hn_config(self, config_text):
        from job_radar.config import parse_config

        return parse_config(config_text + "sources: { hackernews: true }\n")

    def test_hn_posts_are_ranked_alongside_company_boards(self, run, hn_config):
        result = run(cfg=hn_config)
        ranked = [(j.job.company, j.job.title, j.score) for j in result.jobs]
        # Northwind: high 10 + Python, pytest, Playwright, CI/CD 4 + Americas 4 + remote 3
        assert ("Northwind Labs (YC S25)", "Senior QA Automation Engineer", 21.0) in ranked
        # Bluefin: "QA Engineer" found in the post 10 + Cypress 1 + Bogotá 4
        assert ("Bluefin", "Multiple roles", 15.0) in ranked
        assert len(ranked) == len(EXPECTED_RANKING) + 2

    def test_hn_appears_in_source_health(self, run, hn_config):
        report = run(cfg=hn_config).sources[-1]
        assert (report.company, report.ats, report.status, report.fetched) == (
            "Hacker News: Who is hiring?",
            "hackernews",
            "ok",
            5,
        )

    def test_hn_failure_is_reported_like_any_other_board(self, run, hn_config, fixture_client):
        class HnDown:
            def get_json(self, url, params=None):
                if "algolia" in url:
                    raise FetchError(f"{url}: HTTP 503")
                return fixture_client.get_json(url, params)

        result = run(cfg=hn_config, client=HnDown())
        assert [s.company for s in result.failed_sources] == ["Hacker News: Who is hiring?"]
        assert len(result.jobs) == len(EXPECTED_RANKING)
