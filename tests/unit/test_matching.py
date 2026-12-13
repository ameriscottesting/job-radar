"""Whole-word matching. Several cases are regressions from the original app."""

import pytest

from job_radar.matching import TermMatcher, compile_term


@pytest.mark.parametrize(
    ("term", "text", "expected"),
    [
        # Regressions: plain substring matching got all of these wrong.
        pytest.param("AI", "Maintain our email platform", False, id="AI-not-in-email"),
        pytest.param("Java", "Strong JavaScript skills", False, id="Java-not-JavaScript"),
        pytest.param("REST", "Restaurant ordering team", False, id="REST-not-restaurant"),
        # Things that should match.
        pytest.param("AI", "Quality Engineer, AI Products", True, id="AI-word"),
        pytest.param("Java", "Java, Kotlin and Go", True, id="Java-before-comma"),
        pytest.param("C++", "Senior C++ developer", True, id="symbol-at-end"),
        pytest.param("C#", "C# and .NET", True, id="hash-symbol"),
        pytest.param("Node.js", "We use node.js daily", True, id="dot-inside-term"),
        pytest.param("CI/CD", "Own our CI/CD pipelines", True, id="slash-inside-term"),
        pytest.param("QA", "A QA-focused role", True, id="hyphen-is-a-boundary"),
        pytest.param("QA Engineer", "QA\n  Engineer", True, id="any-whitespace-between-words"),
        pytest.param("Bogotá", "Bogota, Colombia", True, id="accent-in-term-only"),
        pytest.param("Bogota", "Bogotá, Colombia", True, id="accent-in-text-only"),
        pytest.param("sdet", "SENIOR SDET", True, id="case-insensitive"),
        # Documented limits.
        pytest.param("SDET", "Hiring SDETs", False, id="no-plural-matching"),
        pytest.param(
            "Development Manager",
            "Partner Development Manager",
            True,
            id="whole-words-still-match-inside-longer-titles",  # handled by exclude.title
        ),
    ],
)
def test_term_matching(term, text, expected):
    assert TermMatcher([term]).matches(text) is expected


def test_find_returns_terms_in_config_order_with_original_spelling():
    matcher = TermMatcher(["Playwright", "Python", "pytest"])
    assert matcher.find("pytest and python, sometimes PLAYWRIGHT") == [
        "Playwright",
        "Python",
        "pytest",
    ]


def test_duplicate_terms_are_collapsed_ignoring_case_and_accents():
    matcher = TermMatcher(["Bogotá", "bogota", "BOGOTA "])
    assert len(matcher) == 1
    assert matcher.find("Bogotá") == ["Bogotá"]


def test_empty_text_matches_nothing():
    matcher = TermMatcher(["QA"])
    assert matcher.find("") == []
    assert matcher.first("") is None


def test_blank_term_is_rejected():
    with pytest.raises(ValueError, match="blank"):
        compile_term("   ")


def test_regex_characters_in_terms_are_treated_literally():
    assert not TermMatcher(["a.b"]).matches("axb")
