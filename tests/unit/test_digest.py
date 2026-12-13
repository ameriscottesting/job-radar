from datetime import date

import pytest

from job_radar import digest
from job_radar.models import RunResult, ScoredJob, SourceReport

TODAY = date(2026, 12, 12)


@pytest.fixture
def result(make_job):
    return RunResult(
        jobs=[
            ScoredJob(
                make_job(job_id="1", title="SDET", salary="$120K"),
                20,
                "high",
                ("title matches 'SDET' (high)",),
                is_new=True,
            ),
            ScoredJob(make_job(job_id="2", title="QA Engineer"), 15, "high", ("remote",)),
        ],
        sources=[SourceReport("Acme", "greenhouse", "acme", fetched=2)],
        fetched_total=2,
    )


def test_subject_counts_new_and_matching(result):
    assert digest.subject(result, TODAY) == "Job radar 2026-12-12: 1 new, 2 matching"


@pytest.mark.parametrize(
    ("broken", "suffix"), [(1, "(1 source need attention)"), (2, "(2 sources need attention)")]
)
def test_subject_flags_broken_sources(result, broken, suffix):
    result.sources += [SourceReport("X", "ashby", f"x{i}", error="HTTP 404") for i in range(broken)]
    assert digest.subject(result, TODAY).endswith(suffix)


def test_markdown_lists_new_jobs_first_with_reasons_and_salary(result):
    text = digest.render_markdown(result, TODAY)
    assert text.index("## New since last run") < text.index("SDET") < text.index("## Still open")
    assert "$120K" in text
    assert "Score 20 — title matches 'SDET' (high)" in text


def test_markdown_says_when_nothing_is_new(result):
    result.jobs = [j for j in result.jobs if not j.is_new]
    assert "_Nothing new today._" in digest.render_markdown(result, TODAY)


def test_limit_hides_extra_jobs_and_says_so(result):
    text = digest.render_markdown(result, TODAY, limit=1)
    assert "QA Engineer" not in text
    assert "1 more matching jobs not shown" in text


def test_failed_and_empty_boards_are_called_out(result):
    result.sources += [
        SourceReport("Initech", "ashby", "initech", error="HTTP 404"),
        SourceReport("Globex", "lever", "globex", fetched=0),
    ]
    text = digest.render_markdown(result, TODAY)
    assert "Boards that need attention" in text
    assert "Initech (ashby/initech): HTTP 404" in text
    assert "Globex (lever/globex): returned 0 jobs" in text


def test_healthy_boards_are_not_called_out(result):
    assert "need attention" not in digest.render_markdown(result, TODAY)


def test_square_brackets_in_titles_cannot_break_markdown_links(result, make_job):
    result.jobs = [ScoredJob(make_job(title="QA [Contract]"), 10, "high", ())]
    assert "[QA (Contract)](https://example.com/jobs/1)" in digest.render_markdown(result, TODAY)


class TestHtml:
    def test_job_board_text_is_escaped(self, result, make_job):
        evil = make_job(title="<script>alert(1)</script>", company="A&B <Corp>")
        result.jobs = [ScoredJob(evil, 10, "high", ("<b>",), is_new=True)]
        body = digest.render_html(result, TODAY)
        assert "<script>" not in body
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body
        assert "A&amp;B &lt;Corp&gt;" in body

    @pytest.mark.parametrize("url", ["javascript:alert(1)", "ftp://x", ""])
    def test_non_web_links_are_neutralised(self, result, make_job, url):
        result.jobs = [ScoredJob(make_job(url=url), 10, "high", (), is_new=True)]
        assert 'href="#"' in digest.render_html(result, TODAY)

    def test_quotes_in_urls_cannot_break_out_of_the_attribute(self, result, make_job):
        job = make_job(url='https://x.test/"onmouseover="alert(1)')
        result.jobs = [ScoredJob(job, 10, "high", (), is_new=True)]
        assert '"onmouseover="' not in digest.render_html(result, TODAY)
