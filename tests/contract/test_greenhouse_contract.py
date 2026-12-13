"""Contract tests: the Greenhouse parser against a saved board response."""

import json
from datetime import timedelta

import pytest

from job_radar.sources import SchemaError, greenhouse
from tests_support import load_fixture


@pytest.fixture
def jobs():
    return greenhouse.parse(load_fixture("greenhouse_acme.json"), "Acme", "acme")


def test_requests_descriptions_with_content_true(fixture_client):
    # Regression: without content=true Greenhouse returns no descriptions at all.
    greenhouse.fetch(fixture_client, "Acme", "acme")
    assert fixture_client.requests == [
        ("https://boards-api.greenhouse.io/v1/boards/acme/jobs", {"content": "true"})
    ]


def test_every_valid_posting_is_parsed_and_broken_ones_skipped(jobs):
    assert [j.job_id for j in jobs] == ["1001", "1002", "1003", "1004", "1005", "1006"]


def test_fields_are_mapped(jobs):
    job = jobs[0]
    assert job.uid == "greenhouse:acme:1001"
    assert job.title == "Senior QA Automation Engineer"
    assert job.company == "Acme"
    assert job.url == "https://boards.greenhouse.io/acme/jobs/1001"
    assert job.locations == ("Remote - LATAM",)
    assert job.remote is True


def test_escaped_html_description_becomes_plain_text(jobs):
    description = jobs[0].description
    assert description.startswith("About the role Build our test automation with Python")
    assert "<" not in description
    assert "&" not in description


def test_first_published_is_preferred_over_updated_at(jobs):
    assert jobs[0].posted_at.isoformat() == "2026-12-09T09:00:00-05:00"
    assert jobs[0].posted_at.utcoffset() == timedelta(hours=-5)
    assert jobs[1].posted_at.isoformat() == "2026-12-10T09:00:00-05:00"  # falls back


def test_semicolon_separated_locations_are_split(jobs):
    assert jobs[5].locations == ("San Francisco, CA", "New York, NY")
    assert jobs[5].remote is False


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(json.loads('{"postings": []}'), id="renamed-top-level-key"),
        pytest.param({"jobs": {"1": {}}}, id="jobs-is-not-a-list"),
        pytest.param([], id="top-level-list"),
    ],
)
def test_api_shape_changes_raise_instead_of_returning_nothing(payload):
    with pytest.raises(SchemaError):
        greenhouse.parse(payload, "Acme", "acme")


def test_empty_board_is_valid():
    assert greenhouse.parse({"jobs": []}, "Acme", "acme") == []


def test_non_object_entries_are_skipped():
    assert greenhouse.parse({"jobs": ["junk", None]}, "Acme", "acme") == []
