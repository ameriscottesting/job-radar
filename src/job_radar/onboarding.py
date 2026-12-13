"""``job-radar add-company``: turn a careers-page link into a config entry.

Works out which job board system (ATS) a company uses from its careers URL,
checks the board really answers, then adds one line to the YAML config
without disturbing anything else in the file (comments included).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from job_radar.config import CompanyConfig, ConfigError, parse_config
from job_radar.http import FetchError, HttpClient
from job_radar.sources import fetch_company


class DetectError(ValueError):
    """The URL doesn't lead to a job board job-radar can read."""


@dataclass(frozen=True)
class BoardRef:
    ats: str
    board: str


_SLUG = r"[A-Za-z0-9][A-Za-z0-9._-]*"

# Board links that can appear inside a company's own careers page.
_EMBEDDED = [
    (
        "greenhouse",
        re.compile(rf"greenhouse\.io/embed/job_board(?:/js)?\?(?:[^\"'>]*&)?for=({_SLUG})"),
    ),
    ("greenhouse", re.compile(rf"(?:boards|job-boards)\.greenhouse\.io/(?!embed\b)({_SLUG})")),
    ("lever", re.compile(rf"jobs\.lever\.co/({_SLUG})")),
    ("ashby", re.compile(rf"jobs\.ashbyhq\.com/({_SLUG})")),
]

_EU_HOSTS = ("jobs.eu.lever.co", "boards.eu.greenhouse.io", "job-boards.eu.greenhouse.io")


def detect_from_url(url: str) -> BoardRef | None:
    parsed = urlparse(url if "://" in url else f"https://{url}")
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]

    if host in _EU_HOSTS:
        raise DetectError(f"{host} is an EU-hosted board, which job-radar can't read yet")
    if host in ("boards.greenhouse.io", "job-boards.greenhouse.io"):
        if parts[:1] == ["embed"]:
            board = parse_qs(parsed.query).get("for", [""])[0]
            return BoardRef("greenhouse", board) if board else None
        return BoardRef("greenhouse", parts[0]) if parts else None
    if host == "boards-api.greenhouse.io" and len(parts) >= 3 and parts[:2] == ["v1", "boards"]:
        return BoardRef("greenhouse", parts[2])
    if host == "jobs.lever.co" and parts:
        return BoardRef("lever", parts[0])
    if host == "api.lever.co" and len(parts) >= 3 and parts[:2] == ["v0", "postings"]:
        return BoardRef("lever", parts[2])
    if host == "jobs.ashbyhq.com" and parts:
        return BoardRef("ashby", parts[0])
    if host == "api.ashbyhq.com" and len(parts) >= 3 and parts[:2] == ["posting-api", "job-board"]:
        return BoardRef("ashby", parts[2])
    return None


def detect_from_html(html: str) -> list[BoardRef]:
    """Every distinct board linked or embedded in a page, in the order found."""
    hits = sorted(
        (
            (match.start(), BoardRef(ats, match.group(1).rstrip(".")))
            for ats, pattern in _EMBEDDED
            for match in pattern.finditer(html)
        ),
        key=lambda hit: hit[0],
    )
    found: list[BoardRef] = []
    for _, ref in hits:
        if ref not in found:
            found.append(ref)
    return found


def resolve(url: str, client: HttpClient) -> BoardRef:
    ref = detect_from_url(url)
    if ref:
        return ref
    try:
        html = client.get_text(url if "://" in url else f"https://{url}")
    except FetchError as exc:
        raise DetectError(f"couldn't open {url} ({exc})") from exc
    refs = detect_from_html(html)
    if not refs:
        raise DetectError(
            f"no Greenhouse, Lever or Ashby board found on {url}. Open one of the job "
            "listings there and try its link instead; it may use a system job-radar "
            "doesn't support."
        )
    if len({(r.ats, r.board) for r in refs}) > 1:
        options = ", ".join(f"{r.ats}:{r.board}" for r in refs)
        raise DetectError(f"that page links to more than one board ({options}); use a job link")
    return refs[0]


def default_name(board: str) -> str:
    return re.sub(r"[-_.]+", " ", board).strip().title()


def count_jobs(client: HttpClient, name: str, ref: BoardRef) -> int:
    return len(fetch_company(client, CompanyConfig(name=name, ats=ref.ats, board=ref.board)))


_NEEDS_QUOTES = re.compile(r"""[:#,\[\]{}&*!|>'"%@`]|^\s|\s$|^-""")


def add_to_config(config_text: str, name: str, ref: BoardRef) -> str:
    """Return the config text with one company line added to the companies list.

    The file is edited as text, not rewritten from parsed YAML, so comments
    and layout survive. The result is validated before it is returned.
    """
    if '"' in name or "\\" in name:
        raise ConfigError("company names can't contain quotes or backslashes")
    shown_name = f'"{name}"' if _NEEDS_QUOTES.search(name) else name

    lines = config_text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"

    start = next(
        (i for i, line in enumerate(lines) if re.match(r"^companies\s*:\s*(#.*)?$", line)), None
    )
    if start is None:
        if any(re.match(r"^companies\s*:", line) for line in lines):
            raise ConfigError("companies is written on one line; add this board by hand")
        entry = f"  - {{ name: {shown_name}, ats: {ref.ats}, board: {ref.board} }}\n"
        new_text = "".join(lines) + f"\ncompanies:\n{entry}"
    else:
        last = start
        indent = "  "
        indent_found = False
        for i in range(start + 1, len(lines)):
            line = lines[i]
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if line[0] in " \t" or stripped.startswith("- "):
                last = i
                item = re.match(r"^(\s*)- ", line)
                if item and not indent_found:
                    indent, indent_found = item.group(1), True
                continue
            break
        entry = f"{indent}- {{ name: {shown_name}, ats: {ref.ats}, board: {ref.board} }}\n"
        new_text = "".join([*lines[: last + 1], entry, *lines[last + 1 :]])

    parse_config(new_text)  # raises ConfigError, e.g. if the board is already listed
    return new_text
