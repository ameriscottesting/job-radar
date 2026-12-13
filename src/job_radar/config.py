"""Loading and validating the YAML search configuration.

Validation is strict on purpose: a typo such as ``ats: greenhose`` should stop
the run with a clear message, not silently fetch nothing for weeks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

SUPPORTED_ATS = ("greenhouse", "lever", "ashby")


class ConfigError(ValueError):
    """The configuration is missing something or contains an invalid value."""


@dataclass(frozen=True)
class CompanyConfig:
    name: str
    ats: str
    board: str


@dataclass(frozen=True)
class Weights:
    title_high: float = 10
    title_medium: float = 6
    title_low: float = 2
    skill: float = 1
    skill_cap: float = 8
    preferred_location: float = 4
    remote: float = 3


@dataclass(frozen=True)
class Config:
    companies: tuple[CompanyConfig, ...]
    titles_high: tuple[str, ...]
    titles_medium: tuple[str, ...] = ()
    titles_low: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    preferred_locations: tuple[str, ...] = ()
    exclude_title: tuple[str, ...] = ()
    exclude_text: tuple[str, ...] = ()
    weights: Weights = field(default_factory=Weights)
    min_score: float = 0
    require_title_match: bool = True
    max_digest_jobs: int = 25
    hackernews: bool = False  # include the monthly HN "Who is hiring?" thread


def load_config(path: str | Path) -> Config:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ConfigError(f"config file not found: {path}") from exc
    return parse_config(text)


def parse_config(text: str) -> Config:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"config is not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError("config must be a YAML mapping at the top level")
    return _build(data)


def _build(data: dict[str, Any]) -> Config:
    sources = _mapping(data, "sources")
    unknown = set(sources) - {"hackernews"}
    if unknown:
        raise ConfigError(f"sources.{sorted(unknown)[0]} is not a known source (try: hackernews)")
    hackernews = sources.get("hackernews", False)
    if not isinstance(hackernews, bool):
        raise ConfigError("sources.hackernews must be true or false")
    companies = _companies(data.get("companies"), allow_empty=hackernews)

    titles = _mapping(data, "titles")
    high = _terms(titles, "high", "titles.high")
    if not high:
        raise ConfigError("titles.high must list at least one job title to look for")

    locations = _mapping(data, "locations")
    exclude = _mapping(data, "exclude")
    weights = _weights(_mapping(data, "weights"))

    min_score = data.get("min_score", 0)
    if not _is_number(min_score) or min_score < 0:
        raise ConfigError("min_score must be a number of 0 or more")

    max_jobs = data.get("max_digest_jobs", 25)
    if isinstance(max_jobs, bool) or not isinstance(max_jobs, int) or max_jobs < 1:
        raise ConfigError("max_digest_jobs must be a whole number of 1 or more")

    require = data.get("require_title_match", True)
    if not isinstance(require, bool):
        raise ConfigError("require_title_match must be true or false")

    return Config(
        companies=companies,
        titles_high=high,
        titles_medium=_terms(titles, "medium", "titles.medium"),
        titles_low=_terms(titles, "low", "titles.low"),
        skills=_terms(data, "skills", "skills"),
        preferred_locations=_terms(locations, "preferred", "locations.preferred"),
        exclude_title=_terms(exclude, "title", "exclude.title"),
        exclude_text=_terms(exclude, "text", "exclude.text"),
        weights=weights,
        min_score=float(min_score),
        require_title_match=require,
        max_digest_jobs=max_jobs,
        hackernews=hackernews,
    )


def _companies(raw: Any, allow_empty: bool = False) -> tuple[CompanyConfig, ...]:
    if raw is None and allow_empty:
        return ()
    if not isinstance(raw, list) or (not raw and not allow_empty):
        raise ConfigError("companies must be a non-empty list (or turn on sources.hackernews)")
    result: list[CompanyConfig] = []
    seen: set[tuple[str, str]] = set()
    for index, item in enumerate(raw, start=1):
        where = f"companies[{index}]"
        if not isinstance(item, dict):
            raise ConfigError(f"{where} must be a mapping with name, ats and board")
        name = _required_str(item, "name", where)
        ats = _required_str(item, "ats", where).lower()
        if ats not in SUPPORTED_ATS:
            raise ConfigError(
                f"{where} ({name}): unknown ats '{ats}'; use one of {', '.join(SUPPORTED_ATS)}"
            )
        board = _required_str(item, "board", where)
        if "/" in board or " " in board:
            raise ConfigError(
                f"{where} ({name}): board should be the slug only, e.g. 'stripe', not '{board}'"
            )
        if (ats, board.lower()) in seen:
            raise ConfigError(f"{where} ({name}): {ats} board '{board}' is listed twice")
        seen.add((ats, board.lower()))
        result.append(CompanyConfig(name=name, ats=ats, board=board))
    return tuple(result)


def _weights(raw: dict[str, Any]) -> Weights:
    defaults = Weights()
    values: dict[str, float] = {}
    for key, value in raw.items():
        if not hasattr(defaults, key):
            raise ConfigError(f"weights.{key} is not a known weight")
        if not _is_number(value) or value < 0:
            raise ConfigError(f"weights.{key} must be a number of 0 or more")
        values[key] = float(value)
    return Weights(**values)


def _mapping(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key) or {}
    if not isinstance(value, dict):
        raise ConfigError(f"{key} must be a mapping")
    return value


def _terms(data: dict[str, Any], key: str, where: str) -> tuple[str, ...]:
    value = data.get(key) or []
    if not isinstance(value, list):
        raise ConfigError(f"{where} must be a list")
    terms: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ConfigError(f"{where} contains a blank or non-text entry: {item!r}")
        terms.append(item.strip())
    return tuple(terms)


def _required_str(item: dict[str, Any], key: str, where: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where} is missing '{key}'")
    return value.strip()


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)
