"""Contract tests: the Hacker News "Who is hiring?" parser.

Unlike the ATS boards, these posts are free text written by hundreds of
different people, so most of these tests are about messy input.
"""

import pytest

from job_radar.sources import SchemaError, hackernews
from tests_support import load_fixture


@pytest.fixture
def jobs():
    return hackernews.parse_thread(load_fixture("hackernews_item_40000001.json"))


@pytest.fixture
def by_id(jobs):
    return {j.job_id: j for j in jobs}


class TestFindingTheThread:
    def test_fetch_finds_the_newest_hiring_thread_then_loads_it(self, fixture_client):
        hackernews.fetch(fixture_client)
        assert fixture_client.requests == [
            (
                "https://hn.algolia.com/api/v1/search_by_date",
                {"tags": "story,author_whoishiring", "hitsPerPage": "10"},
            ),
            ("https://hn.algolia.com/api/v1/items/40000001", None),
        ]

    def test_ignores_the_other_monthly_threads_and_older_months(self):
        assert hackernews.latest_thread_id(load_fixture("hackernews_search.json")) == "40000001"

    def test_no_hiring_thread_is_an_error_not_an_empty_list(self):
        payload = {"hits": [{"objectID": "1", "title": "Ask HN: Who wants to be hired?"}]}
        with pytest.raises(SchemaError, match="no 'Ask HN: Who is hiring\\?' thread"):
            hackernews.latest_thread_id(payload)

    @pytest.mark.parametrize("payload", [{"results": []}, {"hits": {}}, []])
    def test_search_shape_changes_raise(self, payload):
        with pytest.raises(SchemaError):
            hackernews.latest_thread_id(payload)

    @pytest.mark.parametrize("payload", [{"kids": []}, {"children": None}, "oops"])
    def test_thread_shape_changes_raise(self, payload):
        with pytest.raises(SchemaError):
            hackernews.parse_thread(payload)


class TestParsingPosts:
    def test_only_top_level_job_posts_are_kept(self, jobs):
        # Skipped: a "SEEKING WORK" post, a deleted post, a post with no
        # "Company | Role" line, and a reply nested under a post.
        assert [j.job_id for j in jobs] == [
            "40100001",
            "40100002",
            "40100003",
            "40100007",
            "40100008",
        ]

    def test_standard_post(self, by_id):
        job = by_id["40100001"]
        assert job.uid == "hackernews:whoishiring:40100001"
        assert job.company == "Northwind Labs (YC S25)"
        assert job.title == "Senior QA Automation Engineer"
        assert job.locations == ("REMOTE (Americas)",)
        assert job.remote is True
        assert job.salary == "$110k-$140k + equity"
        assert job.url == "https://news.ycombinator.com/item?id=40100001"
        assert job.description.startswith("We build scheduling software for clinics. You'll own")
        assert job.posted_at.isoformat() == "2026-12-01T17:00:00+00:00"

    def test_the_header_line_is_not_repeated_in_the_description(self, by_id):
        assert "Northwind" not in by_id["40100001"].description

    def test_multiple_roles_means_the_roles_are_in_the_body(self, by_id):
        job = by_id["40100002"]
        assert job.title == "Multiple roles"
        assert job.roles_in_description is True
        assert job.locations == ("Bogotá, Colombia", "HYBRID")
        assert job.remote is False

    def test_not_remote_is_not_remote(self, by_id):
        assert by_id["40100003"].remote is False
        assert by_id["40100003"].salary == "€80k–€100k"

    def test_company_is_hiring_style_header(self, by_id):
        job = by_id["40100007"]
        assert job.company == "Orbit Health"
        assert job.title == "SDETs and Data Engineers"
        assert job.locations == ("Remote (US only)",)

    def test_pay_notes_without_a_number_are_not_mistaken_for_a_role(self, by_id):
        job = by_id["40100008"]
        assert job.title == "Product Designer"
        assert job.salary == "Salaries listed per role"


@pytest.mark.parametrize(
    ("segment", "kind"),
    [
        ("Senior QA Engineer", "role"),
        ("Founding engineer, as an owner", "role"),
        ("Engineering Manager, Senior Backend, Senior Frontend", "role"),
        ("Multiple roles", "role"),
        ("REMOTE (worldwide)", "location"),
        ("NYC OR REMOTE", "location"),
        ("ONSITE (in person, not remote)", "location"),
        ("San Francisco, CA & New York City, NY", "location"),
        ("Berlin", "location"),
        ("Remote(Canada)", "location"),
        ("$180k-$225k + equity", "salary"),
        ("£40k–£60k", "salary"),
        ("Salary: ¥10M to ¥14M per year", "salary"),
        ("Founding Engineer + equity", "role"),
        ("Full-time", "employment"),
        ("Full Time", "employment"),
        ("Contract, hourly, 10-20 h/week", "employment"),
        ("https://acme.example/jobs", "url"),
        ("acme.com", "url"),
    ],
)
def test_header_field_classification(segment, kind):
    assert hackernews.classify(segment) == kind


@pytest.mark.parametrize(
    ("header", "remote"),
    [
        ("Acme | SRE | REMOTE (US)", True),
        ("Acme | SRE | NYC or remote", True),
        ("Acme | SRE | ONSITE (in person, not remote)", False),
        ("Acme | SRE | No remote", False),
        ("Acme | SRE | Non-remote", False),
        ("Acme | SRE | Hybrid", False),
    ],
)
def test_remote_detection(header, remote):
    assert hackernews.is_remote(header) is remote


def test_post_with_only_a_header_has_an_empty_description():
    job = hackernews.parse_post({"id": 1, "author": "a", "text": "Acme | QA Engineer | Remote"})
    assert job.title == "QA Engineer"
    assert job.description == ""
