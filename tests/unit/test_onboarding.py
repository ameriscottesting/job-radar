import pytest

from job_radar.config import ConfigError, parse_config
from job_radar.http import FetchError
from job_radar.onboarding import (
    BoardRef,
    DetectError,
    add_to_config,
    default_name,
    detect_from_html,
    detect_from_url,
    resolve,
)


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://boards.greenhouse.io/stripe", BoardRef("greenhouse", "stripe")),
        (
            "https://job-boards.greenhouse.io/anthropic/jobs/123",
            BoardRef("greenhouse", "anthropic"),
        ),
        (
            "https://boards.greenhouse.io/embed/job_board?for=figma&b=x",
            BoardRef("greenhouse", "figma"),
        ),
        (
            "https://boards-api.greenhouse.io/v1/boards/airbnb/jobs",
            BoardRef("greenhouse", "airbnb"),
        ),
        ("https://jobs.lever.co/palantir/abc-123", BoardRef("lever", "palantir")),
        ("https://api.lever.co/v0/postings/palantir", BoardRef("lever", "palantir")),
        ("https://jobs.ashbyhq.com/ramp", BoardRef("ashby", "ramp")),
        ("jobs.ashbyhq.com/openai/1234/application", BoardRef("ashby", "openai")),
        (
            "https://api.ashbyhq.com/posting-api/job-board/notion",
            BoardRef("ashby", "notion"),
        ),
        ("HTTPS://JOBS.LEVER.CO/Globex", BoardRef("lever", "Globex")),
    ],
)
def test_board_is_read_from_job_board_urls(url, expected):
    assert detect_from_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://acme.example/careers",
        "https://boards.greenhouse.io/",
        "https://boards.greenhouse.io/embed/job_board",
        "https://jobs.lever.co",
        "https://wellfound.com/company/acme/jobs",
    ],
)
def test_other_urls_are_not_guessed(url):
    assert detect_from_url(url) is None


def test_eu_hosted_boards_are_refused_with_a_reason():
    with pytest.raises(DetectError, match="EU-hosted"):
        detect_from_url("https://jobs.eu.lever.co/acme")


class TestCareersPages:
    def test_embedded_greenhouse_board(self):
        html = '<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script>'
        assert detect_from_html(html) == [BoardRef("greenhouse", "acme")]

    def test_linked_boards_are_found_once_each_in_order(self):
        html = (
            '<a href="https://jobs.ashbyhq.com/acme/1">QA</a>'
            '<a href="https://jobs.ashbyhq.com/acme/2">SDET</a>'
            '<a href="https://jobs.lever.co/acme-labs">Old board</a>'
        )
        assert detect_from_html(html) == [BoardRef("ashby", "acme"), BoardRef("lever", "acme-labs")]

    def test_a_trailing_full_stop_is_not_part_of_the_slug(self):
        assert detect_from_html("See jobs.lever.co/acme.") == [BoardRef("lever", "acme")]

    def test_page_without_a_board(self):
        assert detect_from_html("<p>Email jobs@acme.example</p>") == []


class FakePageClient:
    def __init__(self, html="", error=None):
        self.html, self.error, self.urls = html, error, []

    def get_text(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        return self.html


class TestResolve:
    def test_job_board_url_needs_no_page_fetch(self):
        client = FakePageClient()
        assert resolve("https://jobs.lever.co/acme", client) == BoardRef("lever", "acme")
        assert client.urls == []

    def test_careers_page_is_fetched_and_scanned(self):
        client = FakePageClient('<iframe src="https://jobs.ashbyhq.com/acme/embed"></iframe>')
        assert resolve("acme.example/careers", client) == BoardRef("ashby", "acme")
        assert client.urls == ["https://acme.example/careers"]

    def test_page_with_no_board_explains_what_to_try(self):
        with pytest.raises(DetectError, match="try its link instead"):
            resolve("https://acme.example/careers", FakePageClient("<p>Nothing</p>"))

    def test_page_linking_two_boards_asks_for_a_job_link(self):
        html = "jobs.lever.co/acme jobs.ashbyhq.com/acme"
        with pytest.raises(DetectError, match="more than one board"):
            resolve("https://acme.example/careers", FakePageClient(html))

    def test_unreachable_page(self):
        with pytest.raises(DetectError, match="couldn't open"):
            resolve("https://acme.example", FakePageClient(error=FetchError("HTTP 403")))


@pytest.mark.parametrize(
    ("board", "name"),
    [("stripe", "Stripe"), ("acme-labs", "Acme Labs"), ("north_wind.io", "North Wind Io")],
)
def test_default_name(board, name):
    assert default_name(board) == name


CONFIG = """\
# My search
companies:
  # board = the slug in the careers URL
  - { name: Stripe, ats: greenhouse, board: stripe }
  - { name: Ramp,   ats: ashby,      board: ramp }

# Titles I want
titles:
  high: [SDET]
"""


class TestAddToConfig:
    def test_new_company_goes_at_the_end_of_the_list_and_comments_survive(self):
        new = add_to_config(CONFIG, "Acme", BoardRef("lever", "acme"))
        assert new == CONFIG.replace(
            "board: ramp }\n",
            "board: ramp }\n  - { name: Acme, ats: lever, board: acme }\n",
        )
        assert [c.board for c in parse_config(new).companies] == ["stripe", "ramp", "acme"]

    def test_names_that_need_yaml_quotes_are_quoted(self):
        new = add_to_config(CONFIG, "Acme: Labs, Inc", BoardRef("lever", "acme"))
        assert '{ name: "Acme: Labs, Inc", ats: lever, board: acme }' in new
        assert parse_config(new).companies[-1].name == "Acme: Labs, Inc"

    def test_list_items_at_column_zero_keep_their_indent(self):
        text = (
            "companies:\n- { name: Stripe, ats: greenhouse, board: stripe }\ntitles: {high: [QA]}\n"
        )
        new = add_to_config(text, "Acme", BoardRef("ashby", "acme"))
        assert "\n- { name: Acme, ats: ashby, board: acme }\ntitles:" in new

    def test_block_style_companies_are_supported(self):
        text = (
            "companies:\n  - name: Stripe\n    ats: greenhouse\n    board: stripe\n"
            "titles: {high: [QA]}\n"
        )
        new = add_to_config(text, "Acme", BoardRef("ashby", "acme"))
        assert len(parse_config(new).companies) == 2

    def test_missing_companies_section_is_created(self):
        text = "sources: { hackernews: true }\ntitles: {high: [QA]}"
        new = add_to_config(text, "Acme", BoardRef("ashby", "acme"))
        assert parse_config(new).companies[0].board == "acme"

    def test_duplicate_board_is_refused(self):
        with pytest.raises(ConfigError, match="listed twice"):
            add_to_config(CONFIG, "Stripe again", BoardRef("greenhouse", "stripe"))

    def test_one_line_companies_list_is_left_to_the_user(self):
        text = (
            "companies: [{ name: Stripe, ats: greenhouse, board: stripe }]\ntitles: {high: [QA]}\n"
        )
        with pytest.raises(ConfigError, match="on one line"):
            add_to_config(text, "Acme", BoardRef("ashby", "acme"))

    def test_quotes_in_names_are_refused(self):
        with pytest.raises(ConfigError, match="quotes"):
            add_to_config(CONFIG, 'Acme "Labs"', BoardRef("ashby", "acme"))
