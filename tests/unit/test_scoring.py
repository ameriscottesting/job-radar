import pytest

from job_radar.config import parse_config
from job_radar.scoring import Scorer

CONFIG = """
companies: [{ name: Acme, ats: greenhouse, board: acme }]
titles:
  high: [SDET, QA Engineer]
  medium: [Test Engineer, QA Engineer]   # QA Engineer deliberately in two tiers
  low: [Software Tester]
skills: [Python, pytest, Playwright, Cypress, Selenium, SQL]
locations: { preferred: [Colombia, LATAM] }
exclude:
  title: [Partner, Sales]
  text: [security clearance]
weights: { skill_cap: 3 }
"""


@pytest.fixture
def scorer():
    return Scorer(parse_config(CONFIG))


def test_title_listed_in_two_tiers_is_only_counted_once(scorer, make_job):
    # The original app added 10 + 5 for "Automation Engineer" this way.
    score = scorer.score(make_job(title="QA Engineer", locations=()))
    assert score.title_tier == "high"
    assert score.value == 10


@pytest.mark.parametrize(
    ("title", "tier", "points"),
    [
        ("Senior SDET", "high", 10),
        ("Test Engineer II", "medium", 6),
        ("Software Tester", "low", 2),
        ("Product Designer", None, 0),
    ],
)
def test_best_title_tier_sets_the_base_score(scorer, make_job, title, tier, points):
    score = scorer.score(make_job(title=title, locations=()))
    assert (score.title_tier, score.value) == (tier, points)


def test_skills_are_counted_once_each_and_capped(scorer, make_job):
    job = make_job(
        title="Product Designer",
        locations=(),
        description="Python, Python, pytest, Playwright, Cypress and Selenium",
    )
    score = scorer.score(job)
    assert score.value == 3  # five distinct skills, capped at skill_cap: 3
    assert "skills: Python, pytest, Playwright, Cypress, Selenium" in score.reasons


def test_skills_in_the_title_count(scorer, make_job):
    assert scorer.score(make_job(title="Python Developer", locations=())).value == 1


def test_preferred_location_matches_any_location_ignoring_accents(scorer, make_job):
    job = make_job(title="Designer", locations=("New York", "Medellin, COLOMBIA"))
    score = scorer.score(job)
    assert score.value == 4
    assert "location matches 'Colombia'" in score.reasons


def test_remote_and_preferred_location_both_count(scorer, make_job):
    job = make_job(title="Designer", locations=("Remote - LATAM",), remote=True)
    assert scorer.score(job).value == 4 + 3


def test_reasons_explain_the_score(scorer, make_job):
    job = make_job(title="SDET", description="SQL", remote=True)
    assert scorer.score(job).reasons == (
        "title matches 'SDET' (high)",
        "skills: SQL",
        "location matches 'Colombia'",
        "remote",
    )


class TestExclusions:
    def test_title_exclusion(self, scorer, make_job):
        job = make_job(title="Partner Development Manager")
        assert scorer.exclusion_reason(job) == "title contains 'Partner'"

    def test_title_exclusion_ignores_the_description(self, scorer, make_job):
        job = make_job(description="You will work with our partner and sales teams")
        assert scorer.exclusion_reason(job) is None

    def test_text_exclusion_checks_the_description(self, scorer, make_job):
        job = make_job(description="Active Security Clearance required.")
        assert scorer.exclusion_reason(job) == "posting mentions 'security clearance'"

    def test_whole_word_exclusion_does_not_drop_lookalikes(self, scorer, make_job):
        assert scorer.exclusion_reason(make_job(title="Salesforce QA Engineer")) is None

    def test_clean_job_is_kept(self, scorer, make_job):
        assert scorer.exclusion_reason(make_job()) is None


class TestRolesListedInThePost:
    def test_title_tiers_are_checked_in_the_post_when_the_title_is_generic(self, scorer, make_job):
        job = make_job(
            title="Multiple roles",
            locations=(),
            description="We're hiring a Senior SDET and a designer.",
            roles_in_description=True,
        )
        score = scorer.score(job)
        assert score.title_tier == "high"
        assert score.reasons[0] == "post mentions 'SDET' (high)"

    def test_a_real_title_always_wins_over_the_post(self, scorer, make_job):
        job = make_job(
            title="Software Tester",
            locations=(),
            description="Join our SDET guild",
            roles_in_description=True,
        )
        assert scorer.score(job).title_tier == "low"

    def test_ordinary_postings_never_match_titles_from_the_description(self, scorer, make_job):
        job = make_job(title="Designer", locations=(), description="Work with our SDET team")
        assert scorer.score(job).title_tier is None
