from pathlib import Path

import pytest

from job_radar.config import ConfigError, Weights, load_config, parse_config

ROOT = Path(__file__).resolve().parents[2]

MINIMAL = """
companies:
  - { name: Acme, ats: greenhouse, board: acme }
titles:
  high: [QA Engineer]
"""


def test_shipped_example_config_is_valid():
    # Guards the file people copy first: it must always load.
    config = load_config(ROOT / "config" / "example.yaml")
    assert config.companies
    assert {c.ats for c in config.companies} <= {"greenhouse", "lever", "ashby"}


def test_minimal_config_gets_defaults():
    config = parse_config(MINIMAL)
    assert config.weights == Weights()
    assert config.min_score == 0
    assert config.require_title_match is True
    assert config.max_digest_jobs == 25
    assert config.skills == ()


def test_ats_name_is_case_insensitive_and_terms_are_trimmed():
    config = parse_config(
        MINIMAL.replace("greenhouse", "GreenHouse").replace("[QA Engineer]", "['  SDET ']")
    )
    assert config.companies[0].ats == "greenhouse"
    assert config.titles_high == ("SDET",)


def test_weights_can_be_partially_overridden():
    config = parse_config(MINIMAL + "weights: { remote: 0, skill: 2.5 }\n")
    assert config.weights.remote == 0
    assert config.weights.skill == 2.5
    assert config.weights.title_high == Weights().title_high


@pytest.mark.parametrize(
    ("text", "message"),
    [
        pytest.param(
            "companies: [acme]\ntitles: {high: [QA]}", "must be a mapping", id="company-not-mapping"
        ),
        pytest.param("- just a list", "mapping at the top level", id="top-level-list"),
        pytest.param("companies: [", "not valid YAML", id="invalid-yaml"),
        pytest.param(
            "titles: {high: [QA]}", "companies must be a non-empty list", id="no-companies"
        ),
        pytest.param(
            MINIMAL.replace("greenhouse", "greenhose"), "unknown ats 'greenhose'", id="ats-typo"
        ),
        pytest.param(MINIMAL.replace(", board: acme", ""), "missing 'board'", id="missing-board"),
        pytest.param(
            MINIMAL.replace("board: acme", "board: https://boards.greenhouse.io/acme"),
            "slug only",
            id="url-instead-of-board",
        ),
        pytest.param(
            MINIMAL.replace(
                "  - { name: Acme, ats: greenhouse, board: acme }",
                "  - { name: Acme, ats: greenhouse, board: acme }\n"
                "  - { name: Acme 2, ats: greenhouse, board: ACME }",
            ),
            "listed twice",
            id="duplicate-board",
        ),
        pytest.param(
            MINIMAL.replace("high: [QA Engineer]", "high: []"),
            "titles.high must list at least one",
            id="no-high-titles",
        ),
        pytest.param(MINIMAL + "skills: Python\n", "skills must be a list", id="skills-not-list"),
        pytest.param(MINIMAL + "skills: [Python, '']\n", "blank", id="blank-skill"),
        pytest.param(MINIMAL + "skills: [Python, 3]\n", "non-text", id="numeric-skill"),
        pytest.param(MINIMAL + "weights: { bonus: 3 }\n", "not a known weight", id="weight-typo"),
        pytest.param(MINIMAL + "weights: { skill: -1 }\n", "0 or more", id="negative-weight"),
        pytest.param(MINIMAL + "weights: { skill: true }\n", "0 or more", id="bool-weight"),
        pytest.param(MINIMAL + "min_score: high\n", "min_score", id="text-min-score"),
        pytest.param(MINIMAL + "max_digest_jobs: 0\n", "max_digest_jobs", id="zero-max-jobs"),
        pytest.param(MINIMAL + "max_digest_jobs: true\n", "max_digest_jobs", id="bool-max-jobs"),
        pytest.param(MINIMAL + "require_title_match: yes please\n", "true or false", id="bad-bool"),
        pytest.param(
            MINIMAL + "locations: [Colombia]\n",
            "locations must be a mapping",
            id="locations-not-mapping",
        ),
    ],
)
def test_invalid_configs_fail_with_a_clear_message(text, message):
    with pytest.raises(ConfigError, match=message):
        parse_config(text)


def test_hackernews_source_is_off_by_default():
    assert parse_config(MINIMAL).hackernews is False


def test_hackernews_alone_is_a_valid_search():
    config = parse_config("sources: { hackernews: true }\ntitles: { high: [SDET] }\n")
    assert config.hackernews is True
    assert config.companies == ()


def test_hackernews_can_be_combined_with_companies():
    config = parse_config(MINIMAL + "sources: { hackernews: true }\n")
    assert config.hackernews is True
    assert len(config.companies) == 1


@pytest.mark.parametrize(
    ("sources", "message"),
    [
        ("{ hackernews: yes please }", "sources.hackernews must be true or false"),
        ("{ wellfound: true }", "sources.wellfound is not a known source"),
        ("{ hackernews: false }", "companies must be a non-empty list"),
    ],
)
def test_invalid_sources(sources, message):
    text = "sources: " + sources + "\ntitles: { high: [SDET] }\n"
    with pytest.raises(ConfigError, match=message):
        parse_config(text)


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yaml")
