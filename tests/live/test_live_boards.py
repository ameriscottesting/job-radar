"""Live smoke tests against the real job boards in config/example.yaml.

Skipped unless pytest is run with --run-live. A scheduled GitHub Actions job
runs them every day, so if Greenhouse, Lever or Ashby changes its API, or a
company moves to a different ATS, the build goes red instead of the digest
silently shrinking.
"""

from pathlib import Path

import pytest

from job_radar.config import load_config
from job_radar.http import RequestsClient
from job_radar.sources import fetch_company, hackernews

EXAMPLE = Path(__file__).resolve().parents[2] / "config" / "example.yaml"
COMPANIES = load_config(EXAMPLE).companies

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def client():
    return RequestsClient(timeout=30, retries=2)


@pytest.mark.parametrize("company", COMPANIES, ids=lambda c: f"{c.ats}-{c.board}")
def test_board_answers_in_the_expected_shape(client, company):
    jobs = fetch_company(client, company)  # raises SchemaError if the API changed

    assert jobs, (
        f"{company.name} returned 0 postings: the board name may be wrong, or the company "
        f"may have moved off {company.ats}"
    )
    for job in jobs:
        assert job.title.strip()
        assert job.url.startswith("https://")
        assert job.job_id
    assert len({j.uid for j in jobs}) == len(jobs), "job ids are not unique"


@pytest.mark.parametrize(
    "company", [c for c in COMPANIES if c.ats == "greenhouse"][:1], ids=lambda c: c.board
)
def test_greenhouse_still_returns_descriptions(client, company):
    jobs = fetch_company(client, company)
    with_text = [j for j in jobs if len(j.description) > 200]
    assert len(with_text) > len(jobs) // 2, "most postings came back without a description"


def test_hacker_news_latest_who_is_hiring_thread(client):
    jobs = hackernews.fetch(client)
    # A typical thread has 200-400 posts; well under that means parsing broke.
    assert len(jobs) >= 50, f"only {len(jobs)} posts parsed from the latest thread"
    with_titles = [j for j in jobs if j.title != hackernews.MULTIPLE_ROLES]
    assert len(with_titles) >= len(jobs) // 2, "most posts lost their job title"
    assert all(j.company for j in jobs)
    assert any(j.remote for j in jobs)
