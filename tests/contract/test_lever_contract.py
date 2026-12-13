"""Contract tests: the Lever parser against a saved board response."""

import pytest

from job_radar.sources import SchemaError, lever
from tests_support import load_fixture


@pytest.fixture
def jobs():
    return lever.parse(load_fixture("lever_globex.json"), "Globex", "globex")


def test_requests_json_mode(fixture_client):
    lever.fetch(fixture_client, "Globex", "globex")
    assert fixture_client.requests == [
        ("https://api.lever.co/v0/postings/globex", {"mode": "json"})
    ]


def test_fields_are_mapped(jobs):
    sdet = jobs[0]
    assert sdet.uid == "lever:globex:a1b2c3d4-0001"
    assert sdet.title == "SDET"
    assert sdet.url == "https://jobs.lever.co/globex/a1b2c3d4-0001"
    assert sdet.posted_at.year == 2025


def test_location_is_a_string_and_all_locations_are_used(jobs):
    # Regression: the original app treated categories.location as a list.
    assert jobs[0].locations == ("Bogotá, Colombia", "Medellín, Colombia")
    assert jobs[2].locations == ("London",)


def test_hybrid_is_not_remote_but_remote_workplace_is(jobs):
    assert jobs[0].remote is False
    assert jobs[1].remote is True


def test_description_includes_lists_and_additional_sections(jobs):
    text = jobs[0].description
    for fragment in (
        "Join our quality team.",
        "Requirements",
        "Cypress or Playwright",
        "CI/CD pipelines",
        "We use GitHub Actions.",
    ):
        assert fragment in text


def test_html_description_is_used_when_plain_text_is_empty(jobs):
    assert jobs[1].description == "Manual and exploratory testing with SQL."


def test_postings_missing_required_fields_are_skipped():
    payload = [{"text": "No id"}, {"id": "x", "hostedUrl": "https://x"}, "junk"]
    assert lever.parse(payload, "Globex", "globex") == []


def test_api_shape_change_raises():
    with pytest.raises(SchemaError):
        lever.parse({"postings": []}, "Globex", "globex")
