"""The command line, run in-process against saved board responses."""

import json
import logging

import pytest

from job_radar.cli import EXIT_ALL_SOURCES_FAILED, EXIT_OK, EXIT_USAGE, main
from job_radar.http import FetchError, FixtureClient
from tests_support import FIXTURES

EMAIL_ENV = {
    "SMTP_HOST": "smtp.example.com",
    "SMTP_USER": "me@example.com",
    "SMTP_PASSWORD": "pw",
    "DIGEST_TO": "me@example.com",
}


@pytest.fixture
def config_file(tmp_path, config_text):
    path = tmp_path / "search.yaml"
    path.write_text(config_text, encoding="utf-8")
    return path


@pytest.fixture
def run_cli(tmp_path, config_file):
    def _run(*extra, env=None, client=None, sender=None):
        argv = [
            "run",
            "--config",
            str(config_file),
            "--fixtures",
            str(FIXTURES),
            "--state",
            str(tmp_path / "state" / "seen.json"),
            "--out",
            str(tmp_path / "out"),
            "--today",
            "2026-12-12",
            *extra,
        ]
        kwargs = {"env": env or {}}
        if client:
            kwargs["client"] = client
        if sender:
            kwargs["sender"] = sender
        return main(argv, **kwargs)

    return _run


def test_run_writes_markdown_html_and_json(run_cli, tmp_path):
    assert run_cli() == EXIT_OK
    out = tmp_path / "out"
    markdown = (out / "digest.md").read_text(encoding="utf-8")
    assert markdown.startswith("# Job radar 2026-12-12: 5 new, 5 matching")
    assert "<html>" in (out / "digest.html").read_text(encoding="utf-8")
    rows = json.loads((out / "jobs.json").read_text(encoding="utf-8"))
    assert rows[0]["uid"] == "greenhouse:acme:1001"
    assert rows[0]["is_new"] is True
    assert rows[0]["posted_at"] == "2026-12-09T09:00:00-05:00"
    assert (tmp_path / "state" / "seen.json").exists()


def test_second_run_reports_nothing_new(run_cli, tmp_path):
    run_cli()
    run_cli()
    assert "0 new, 5 matching" in (tmp_path / "out" / "digest.md").read_text(encoding="utf-8")


def test_email_is_sent_when_asked(run_cli):
    sent = []
    code = run_cli("--email", env=EMAIL_ENV, sender=lambda *args: sent.append(args))
    assert code == EXIT_OK
    [(settings, subject, text, html)] = sent
    assert settings.host == "smtp.example.com"
    assert subject == "Job radar 2026-12-12: 5 new, 5 matching"
    assert "SDET" in text
    assert "SDET" in html


def test_missing_email_settings_fail_before_fetching(run_cli, tmp_path, capsys):
    assert run_cli("--email", env={}) == EXIT_USAGE
    assert "missing email settings" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_all_boards_failing_exits_2_without_saving_state_or_emailing(run_cli, tmp_path):
    class Down:
        def get_json(self, url, params=None):
            raise FetchError("HTTP 503")

    sent = []
    code = run_cli("--email", env=EMAIL_ENV, client=Down(), sender=lambda *a: sent.append(a))
    assert code == EXIT_ALL_SOURCES_FAILED
    assert sent == []
    assert not (tmp_path / "state" / "seen.json").exists()
    assert "need attention" in (tmp_path / "out" / "digest.md").read_text(encoding="utf-8")


def test_config_can_come_from_an_environment_variable(tmp_path, config_text):
    code = main(
        [
            "run",
            "--fixtures",
            str(FIXTURES),
            "--state",
            str(tmp_path / "s.json"),
            "--out",
            str(tmp_path / "out"),
        ],
        env={"JOB_RADAR_CONFIG": config_text},
    )
    assert code == EXIT_OK


def test_no_config_at_all_is_a_usage_error(capsys):
    assert main(["check-config"], env={}) == EXIT_USAGE
    assert "JOB_RADAR_CONFIG" in capsys.readouterr().err


def test_check_config_reports_ok(config_file, capsys):
    assert main(["check-config", "--config", str(config_file)], env={}) == EXIT_OK
    assert "Config OK: 3 boards" in capsys.readouterr().out


def test_check_config_reports_errors(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("companies: []\n", encoding="utf-8")
    assert main(["check-config", "--config", str(bad)], env={}) == EXIT_USAGE
    assert "Config error: companies must be a non-empty list" in capsys.readouterr().err


def test_logs_contain_counts_but_never_job_titles(run_cli, caplog):
    # On a public repo, GitHub Actions logs are public. Your search should not be.
    with caplog.at_level(logging.INFO):
        run_cli()
    assert "Acme (greenhouse): ok, 6 jobs" in caplog.text
    for title in ("Senior QA Automation Engineer", "SDET", "Quality Engineer, AI Products"):
        assert title not in caplog.text


class TestAddCompany:
    """`job-radar add-company`, with the fixture boards standing in for the web."""

    class Client(FixtureClient):
        PAGE = "https://acme.example/careers"

        def get_text(self, url):
            if url != self.PAGE:
                raise FetchError(f"{url}: HTTP 404")
            return '<a href="https://jobs.lever.co/globex">Jobs</a>'

    @pytest.fixture
    def search(self, tmp_path):
        path = tmp_path / "search.yaml"
        path.write_text(
            "companies:\n  - { name: Acme, ats: greenhouse, board: acme }\n"
            "titles:\n  high: [SDET]\n",
            encoding="utf-8",
        )
        return path

    def add(self, search, *args):
        return main(
            ["add-company", *args, "--config", str(search)], env={}, client=self.Client(FIXTURES)
        )

    def test_adds_a_board_from_a_job_link(self, search, capsys):
        assert self.add(search, "https://jobs.ashbyhq.com/initech/f00d-0001") == EXIT_OK
        assert "Added Initech (ashby/initech): 2 open jobs" in capsys.readouterr().out
        assert "  - { name: Initech, ats: ashby, board: initech }\n" in search.read_text()

    def test_finds_the_board_behind_a_company_careers_page(self, search, capsys):
        assert self.add(search, "https://acme.example/careers", "--name", "Globex Corp") == 0
        assert "Added Globex Corp (lever/globex): 3 open jobs" in capsys.readouterr().out

    def test_dry_run_changes_nothing(self, search, capsys):
        before = search.read_text()
        assert self.add(search, "https://jobs.lever.co/globex", "--dry-run") == EXIT_OK
        assert "Would add Globex" in capsys.readouterr().out
        assert search.read_text() == before

    def test_board_that_does_not_answer_is_not_added(self, search, capsys):
        before = search.read_text()
        assert self.add(search, "https://jobs.lever.co/nobody") == EXIT_USAGE
        assert "didn't answer" in capsys.readouterr().err
        assert search.read_text() == before

    def test_empty_board_needs_allow_empty(self, search, tmp_path, capsys, monkeypatch):
        monkeypatch.setattr("job_radar.onboarding.count_jobs", lambda *a: 0)
        assert self.add(search, "https://jobs.lever.co/globex") == EXIT_USAGE
        assert "no open jobs" in capsys.readouterr().err
        assert self.add(search, "https://jobs.lever.co/globex", "--allow-empty") == EXIT_OK

    def test_already_listed_board_is_refused(self, search, capsys):
        assert self.add(search, "https://boards.greenhouse.io/acme") == EXIT_USAGE
        assert "listed twice" in capsys.readouterr().err

    def test_page_without_a_board(self, search, capsys):
        assert self.add(search, "https://unknown.example/jobs") == EXIT_USAGE
        assert "Couldn't find a job board" in capsys.readouterr().err

    def test_missing_config_file(self, tmp_path, capsys):
        code = main(
            [
                "add-company",
                "https://jobs.lever.co/globex",
                "--config",
                str(tmp_path / "nope.yaml"),
            ],
            env={},
            client=self.Client(FIXTURES),
        )
        assert code == EXIT_USAGE
        assert "not found" in capsys.readouterr().err
