from __future__ import annotations

from pathlib import Path

import pytest

from job_radar.config import Config, parse_config
from job_radar.http import FixtureClient
from job_radar.models import Job

FIXTURES = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parent.parent

# A fixed search used by the tests and the CI demo, so that editing
# config/example.yaml for a real search never breaks the test suite.
TEST_CONFIG = (FIXTURES / "demo.yaml").read_text(encoding="utf-8")

BROKEN_BOARDS = """
  - { name: Hooli,    ats: greenhouse, board: changedapi }
  - { name: Umbrella, ats: lever,      board: missing }
"""


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-live", action="store_true", help="also run tests that call the real job boards"
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--run-live"):
        return
    skip_live = pytest.mark.skip(reason="calls real job boards; pass --run-live to include")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)


@pytest.fixture
def config_text() -> str:
    return TEST_CONFIG


@pytest.fixture
def config() -> Config:
    return parse_config(TEST_CONFIG)


@pytest.fixture
def config_with_broken_boards() -> Config:
    text = TEST_CONFIG.replace(
        "  - { name: Initech, ats: ashby,      board: initech }\n",
        "  - { name: Initech, ats: ashby,      board: initech }\n" + BROKEN_BOARDS.lstrip("\n"),
    )
    return parse_config(text)


@pytest.fixture
def fixture_client() -> FixtureClient:
    return FixtureClient(FIXTURES)


@pytest.fixture
def make_job():
    """Build a Job with sensible defaults; override only what a test cares about."""

    def _make(**overrides) -> Job:
        values = {
            "source": "greenhouse",
            "company": "Acme",
            "board": "acme",
            "job_id": "1",
            "title": "QA Engineer",
            "url": "https://example.com/jobs/1",
            "locations": ("Bogotá, Colombia",),
            "remote": False,
            "description": "",
        }
        values.update(overrides)
        return Job(**values)

    return _make
