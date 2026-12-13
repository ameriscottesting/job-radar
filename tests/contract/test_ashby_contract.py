"""Contract tests: the Ashby parser against a saved board response."""

import pytest

from job_radar.sources import SchemaError, ashby
from tests_support import load_fixture


@pytest.fixture
def jobs():
    return ashby.parse(load_fixture("ashby_initech.json"), "Initech", "initech")


def test_uses_the_documented_posting_api(fixture_client):
    # Regression: the original app called jobs.ashbyhq.com/<board>/api/jobs,
    # which is not an API, so every Ashby company returned nothing.
    ashby.fetch(fixture_client, "Initech", "initech")
    assert fixture_client.requests == [
        ("https://api.ashbyhq.com/posting-api/job-board/initech", {"includeCompensation": "true"})
    ]


def test_unlisted_postings_are_skipped(jobs):
    assert [j.title for j in jobs] == ["Quality Engineer, AI Products", "Software Tester"]


def test_fields_are_mapped(jobs):
    job = jobs[0]
    assert job.uid == "ashby:initech:f00d-0001"
    assert job.url == "https://jobs.ashbyhq.com/initech/f00d-0001"
    assert job.remote is True
    assert job.salary == "$120K – $150K"
    assert job.posted_at.isoformat() == "2026-12-01T15:00:00+00:00"
    assert "LLM features using Python and Claude" in job.description


def test_secondary_locations_are_included(jobs):
    assert jobs[1].locations == ("London", "Edinburgh")
    assert jobs[1].remote is False


def test_html_description_is_used_when_plain_text_is_missing(jobs):
    assert jobs[1].description == "Exploratory testing & Jira."


def test_job_url_is_the_identity_when_id_is_missing():
    payload = {"jobs": [{"title": "QA", "jobUrl": "https://jobs.ashbyhq.com/i/abc"}]}
    [job] = ashby.parse(payload, "Initech", "initech")
    assert job.job_id == "https://jobs.ashbyhq.com/i/abc"
    assert job.salary is None


@pytest.mark.parametrize("payload", [{"results": []}, {"jobs": None}, "oops"])
def test_api_shape_changes_raise(payload):
    with pytest.raises(SchemaError):
        ashby.parse(payload, "Initech", "initech")


def test_junk_entries_and_postings_without_title_or_url_are_skipped():
    payload = {
        "jobs": [
            "junk",
            {"title": "QA"},
            {"jobUrl": "https://x"},
            {"title": "QA", "jobUrl": "https://x", "compensation": {}},
        ]
    }
    [job] = ashby.parse(payload, "Initech", "initech")
    assert job.salary is None
