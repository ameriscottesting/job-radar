# Test strategy

job-radar is a small tool, but it fails in quiet, expensive ways: if a job
board changes its API, the daily email just gets shorter, and nobody notices
the role they missed. So the tests focus less on line-by-line correctness and
more on one question: **will a failure be loud?**

## The layers

| Layer | Tests | Runs | What it protects |
|---|---|---|---|
| **Unit** (`tests/unit`) | 171 | every push | Matching, scoring, config validation, de-duplication, state, rendering, HTTP retries, email, careers-URL detection and config editing |
| **Contract** (`tests/contract`) | 71 | every push | Each source's parser against a saved response: field mapping, edge cases, and *raising* on an unexpected format |
| **Integration** (`tests/integration`) | 31 | every push | The whole pipeline and CLI against fixture boards: ranking, exit codes, files written, `add-company`, privacy of logs |
| **Live** (`tests/live`) | 12 | daily, scheduled | The real Greenhouse, Lever, Ashby and Hacker News APIs still answer in the shape the parsers expect |
| **Mutation smoke** (`scripts/mutation_smoke.py`) | 10 mutants | every push | The suite actually catches the bugs it claims to |

All but the live tests are offline and deterministic: no network, no clock
(the date is injected), no sleeps (retry backoff is injected), and they run in
well under a second.

## Risks, and the tests that cover them

This project started from an existing job scraper. Reviewing it turned up the
failures below, and each one now has a test that would fail if it came back.

| Risk | Example of it going wrong | Covered by |
|---|---|---|
| A board silently returns nothing | The original app called a non-existent Ashby URL; three companies returned 0 jobs every day with no warning | `test_uses_the_documented_posting_api`; parsers raise `SchemaError` on unexpected shapes (`test_api_shape_changes_raise*`); boards with 0 jobs are flagged in the digest; live tests |
| Descriptions missing, so ranking is meaningless | Greenhouse returns no descriptions unless asked for `content=true` | `test_requests_descriptions_with_content_true`; live `test_greenhouse_still_returns_descriptions` |
| False-positive matches | `"AI" in "email"`, `"Java" in "JavaScript"` | Parametrised regression cases in `test_matching.py` |
| Inflated scores | A title listed in two tiers scored 10 + 5 | `test_title_listed_in_two_tiers_is_only_counted_once` |
| Wrong data types from an API | Lever's `categories.location` is a string, not a list | `test_location_is_a_string_and_all_locations_are_used` |
| One bad board breaks the run | An exception in one fetcher | `test_broken_boards_are_reported_and_the_rest_still_work`, `test_an_unexpected_crash_in_one_board_is_contained` |
| Every board down, digest says "nothing new" | Network outage looks like a quiet day | `test_all_boards_failing_exits_2_without_saving_state_or_emailing` |
| Config typos fail silently | `ats: greenhose` | 23 parametrised cases in `test_config.py`, each checking the error message a user would see |
| Free-text posts misread | HN headers come in any order: `Qualcomm \| Canada \| Full Time \| Engineer` | 19 field-classification cases and 6 remote-detection cases in `test_hackernews_contract.py`, modelled on the shapes seen in a real thread |
| "Not remote" read as remote | `ONSITE (in person, not remote)` | `test_remote_detection`, plus a mutant that removes the negation check |
| Roles hidden in the post body are missed | `Acme \| Multiple roles \| Remote` | `TestRolesListedInThePost` and the HN pipeline test |
| `add-company` corrupts a hand-edited config | Comments lost, or a duplicate board written | `TestAddToConfig` checks the exact text written, and the result is re-validated before saving |
| HTML injection in the email | A job title containing `<script>` or a `javascript:` link | `TestHtml` in `test_digest.py` |
| Private search leaks through public CI logs | Job titles printed in a public Actions log | `test_logs_contain_counts_but_never_job_titles` |
| Corrupt state file stops the digest | Half-written `seen.json` | `test_corrupt_file_is_ignored_with_a_warning`; writes are atomic |

## About the fixtures

The fixture responses in `tests/fixtures` are small, hand-built files that
follow each source's documented format, with awkward cases planted on purpose:
duplicated roles in two cities, escaped HTML, unlisted postings, missing
fields, accented place names, and postings that should be excluded. The
Hacker News posts are invented companies, written to match the header styles
found in a real thread, so no real person's post is copied into the repo.
`tests/fixtures/demo.yaml` is the search they are scored against.

Because they're hand-built, they could drift from reality. Two things guard
against that:

1. The **live tests** run daily against real boards and fail if the real
   format no longer parses.
2. `python scripts/record_fixtures.py greenhouse:stripe ashby:openai` saves
   trimmed real responses to `recorded/` for a side-by-side comparison.

The expected ranking in `tests/integration/test_pipeline.py` is worked out by
hand in the comments, so a change in scoring behaviour shows up as a readable
diff rather than a mystery number.

## Mutation smoke test

Coverage shows which lines ran, not whether a test would notice them being
wrong. `scripts/mutation_smoke.py` puts ten known bugs back into a copy of
the code, one at a time, and checks the suite fails for each. A mutant that
survives means a test is missing. (The script was itself checked by giving it
a no-op "mutation", which correctly survives.)

## Running the tests

```bash
pip install -e ".[dev]"

pytest                                  # unit + contract + integration
pytest --cov --cov-branch               # with coverage (CI requires 90%)
pytest tests/live --run-live            # real job boards (needs internet)
python scripts/mutation_smoke.py        # known-bug mutants
ruff check . && ruff format --check .   # lint and formatting
```

## Not covered, on purpose

- **Real SMTP delivery.** The email is built and handed to an injected SMTP
  client; sending through Gmail itself is left to the first manual run.
- **GitHub Actions caching of `seen.json`.** That's platform behaviour; the
  state file logic it relies on is unit-tested.
- **Ranking quality.** Whether a score of 18 "feels right" is a product
  question tuned in the YAML weights, not something a test can settle.
