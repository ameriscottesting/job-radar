"""Check that the test suite would catch the bugs the original app shipped with.

Each "mutant" puts one known bug back into a copy of the source, runs the
offline tests, and expects at least one test to fail. A mutant that survives
means a gap in the tests.

    python scripts/mutation_smoke.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MUTANTS = [
    (
        "Greenhouse fetched without descriptions",
        "sources/greenhouse.py",
        'params={"content": "true"}',
        "params=None",
    ),
    (
        "Ashby called on its old, non-API URL",
        "sources/ashby.py",
        "https://api.ashbyhq.com/posting-api/job-board/{board}",
        "https://jobs.ashbyhq.com/{board}/api/jobs",
    ),
    (
        "Substring matching ('AI' matches 'email')",
        "matching.py",
        'rf"(?<!\\w){body}(?!\\w)"',
        "body",
    ),
    ("A title in two tiers scores twice", "scoring.py", "                break\n", "\n"),
    (
        "Job board text not escaped in the email",
        "digest.py",
        "    e = html.escape\n    job = item.job",
        "    e = str\n    job = item.job",
    ),
    (
        "API format change swallowed as 'zero jobs'",
        "sources/greenhouse.py",
        "raise SchemaError(\"expected an object with a 'jobs' list\")",
        "return []",
    ),
    (
        "Seen-jobs state saved even when every board failed",
        "cli.py",
        "        return EXIT_ALL_SOURCES_FAILED",
        "        seen.save()\n        return EXIT_ALL_SOURCES_FAILED",
    ),
    (
        "HN 'not remote' posts counted as remote",
        "sources/hackernews.py",
        "and not _NOT_REMOTE.search(header)",
        "",
    ),
    (
        "Roles listed in an HN post body ignored",
        "scoring.py",
        "        if job.roles_in_description:",
        "        if False:",
    ),
    (
        "add-company writes a config without validating it",
        "onboarding.py",
        "    parse_config(new_text)  # raises",
        "    # parse_config(new_text)  # raises",
    ),
]


def main() -> int:
    survivors = []
    for name, rel_path, before, after in MUTANTS:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            shutil.copytree(ROOT / "src", tmp_root / "src")
            target = tmp_root / "src" / "job_radar" / rel_path
            text = target.read_text(encoding="utf-8")
            if before not in text:
                print(f"?  {name}: pattern not found, update this script")
                survivors.append(name)
                continue
            target.write_text(text.replace(before, after, 1), encoding="utf-8")
            env = {**os.environ, "PYTHONPATH": str(tmp_root / "src")}
            run = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "-x",
                    "-p",
                    "no:cacheprovider",
                    "-o",
                    f"pythonpath={tmp_root / 'src'} {ROOT / 'tests'}",
                    str(ROOT / "tests"),
                ],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
            )
            caught = run.returncode != 0
            print(f"{'✓' if caught else '✗'}  {name}: {'caught' if caught else 'SURVIVED'}")
            if not caught:
                survivors.append(name)
    print(f"\n{len(MUTANTS) - len(survivors)}/{len(MUTANTS)} mutants caught")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
