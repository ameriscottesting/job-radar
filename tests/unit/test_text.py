from datetime import UTC, datetime, timedelta, timezone

import pytest

from job_radar.text import fold, html_to_text, parse_epoch_ms, parse_iso


class TestHtmlToText:
    def test_greenhouse_style_escaped_html_is_unescaped_then_stripped(self):
        raw = "&lt;p&gt;Use &lt;strong&gt;Python&lt;/strong&gt;&amp;nbsp;daily&lt;/p&gt;"
        assert html_to_text(raw) == "Use Python daily"

    def test_plain_html(self):
        assert html_to_text("<ul><li>One</li><li>Two</li></ul>") == "One Two"

    def test_script_and_style_content_is_dropped(self):
        raw = "<style>p{color:red}</style><p>Hi</p><script>alert(1)</script>"
        assert html_to_text(raw) == "Hi"

    def test_literal_ampersand_survives(self):
        assert html_to_text("<p>Q&amp;A testing</p>") == "Q&A testing"

    @pytest.mark.parametrize("empty", [None, ""])
    def test_empty_input(self, empty):
        assert html_to_text(empty) == ""


def test_fold_strips_accents_and_case():
    assert fold("Bogotá MEDELLÍN São Paulo") == "bogota medellin sao paulo"


class TestDates:
    def test_iso_with_z_suffix(self):
        assert parse_iso("2026-12-01T15:00:00Z") == datetime(2026, 12, 1, 15, tzinfo=UTC)

    def test_iso_with_offset_keeps_offset(self):
        parsed = parse_iso("2026-12-10T09:00:00-05:00")
        assert parsed.utcoffset() == timedelta(hours=-5)
        assert parsed == datetime(2026, 12, 10, 9, tzinfo=timezone(timedelta(hours=-5)))

    def test_naive_iso_is_assumed_utc(self):
        assert parse_iso("2026-12-01T15:00:00").tzinfo is UTC

    @pytest.mark.parametrize("bad", [None, "", "yesterday", 12345])
    def test_bad_iso_values_give_none(self, bad):
        assert parse_iso(bad) is None

    def test_epoch_milliseconds(self):
        assert parse_epoch_ms(1765200000000) == datetime(2025, 12, 8, 13, 20, tzinfo=UTC)

    @pytest.mark.parametrize("bad", [None, "1765200000000", True, 10**30])
    def test_bad_epoch_values_give_none(self, bad):
        assert parse_epoch_ms(bad) is None
