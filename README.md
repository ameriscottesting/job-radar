# job-radar

[![CI](https://github.com/ameriscottesting/job-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/ameriscottesting/job-radar/actions/workflows/ci.yml)
[![Live board check](https://github.com/ameriscottesting/job-radar/actions/workflows/live-check.yml/badge.svg)](https://github.com/ameriscottesting/job-radar/actions/workflows/live-check.yml)

A daily, ranked email of new job openings, pulled straight from the
company job boards behind most tech careers pages (Greenhouse, Lever and Ashby),
plus the monthly Hacker News "Who is hiring?" thread for startup roles.

You list the companies you care about and describe the roles you want. Every
morning job-radar fetches every opening, drops the ones that don't fit, scores
the rest, and emails you what's **new since yesterday**, with the reasons each
job scored the way it did.

> **For reviewers:** the interesting part is the testing.
> [TESTING.md](TESTING.md) explains the strategy: four test layers, a
> risk-to-test map, a daily live check against the real APIs, and a mutation
> smoke test that proves the suite catches known bugs. The Hacker News source
> is the interesting one: it parses free text written by hundreds of people.

## What a digest looks like

```text
### Senior QA Automation Engineer
- Acme · Remote - LATAM; New York, NY
- Score 23 — title matches 'QA Automation Engineer' (high); skills: Python,
  pytest, Playwright, Postman, API testing, CI/CD; location matches 'LATAM'; remote
```

If a board fails or suddenly returns zero jobs, the digest says so at the top
instead of quietly getting shorter.

## Quick start

```bash
git clone https://github.com/ameriscottesting/job-radar.git
cd job-radar
pip install -e ".[dev]"

# Try it offline on the bundled sample boards
job-radar run --config tests/fixtures/demo.yaml --fixtures tests/fixtures --out out
cat out/digest.md

# Then on real boards
cp config/example.yaml my-search.yaml      # edit to suit your search
job-radar check-config --config my-search.yaml
job-radar run --config my-search.yaml
```

Each run writes `out/digest.md`, `out/digest.html` and `out/jobs.json`, and
remembers what you've seen in `.job-radar/seen.json`.

## Configuring a search

Everything lives in one YAML file. See [`config/example.yaml`](config/example.yaml).

| Section | What it does |
|---|---|
| `sources.hackernews` | `true` adds every post from the latest "Ask HN: Who is hiring?" thread |
| `companies` | Boards to fetch. The `board` is the slug in the careers URL: `boards.greenhouse.io/<board>`, `jobs.lever.co/<board>` or `jobs.ashbyhq.com/<board>` |
| `titles` | `high` / `medium` / `low` title tiers. Only the best tier matching a job's title counts |
| `skills` | Each skill found in the title or description adds points, up to a cap |
| `locations.preferred` | Extra points when a job's location matches (accents ignored) |
| `exclude.title` / `exclude.text` | Drop jobs whose title, or title and description, mention these |
| `weights`, `min_score` | Tune the scoring |

### Adding companies

Found a startup you like (on Wellfound, LinkedIn, anywhere)? Give job-radar
its careers page or any of its job links:

```bash
job-radar add-company https://acme.example/careers --config my-search.yaml
# Added Acme (ashby/acme): 14 open jobs
```

It works out whether the company uses Greenhouse, Lever or Ashby (looking
inside the careers page if it has to), checks the board actually answers, and
adds one line to your config without touching your comments. Use `--dry-run`
to preview, or `--name` to set the company name.

### Hacker News "Who is hiring?"

On the first weekday of each month, hundreds of companies, mostly startups,
post openings in one Hacker News thread. job-radar reads the latest thread
through the [official public HN API](https://hn.algolia.com/api), splits each
post's `Company | Role | Location | Salary` line into fields, and scores the
posts like any other job. Posts that say "Multiple roles" are matched against
the roles named in the post itself. Links go to the post on Hacker News.

All matching is **whole-word, case- and accent-insensitive**: `Java` doesn't
match "JavaScript", `AI` doesn't match "email", and `Bogota` matches "Bogotá".

## Running it every day on GitHub Actions

1. Push this repo to GitHub.
2. In **Settings → Secrets and variables → Actions**, add:
   - `JOB_RADAR_CONFIG`: the full text of your search YAML, so your search stays private
   - `SMTP_HOST` (e.g. `smtp.gmail.com`), `SMTP_USER`, `SMTP_PASSWORD`, `DIGEST_TO`
     (for Gmail, `SMTP_PASSWORD` is an [app password](https://support.google.com/accounts/answer/185833))
3. Run **Actions → Daily digest → Run workflow** once to test it.

Three workflows are included:

| Workflow | When | What |
|---|---|---|
| `ci.yml` | every push and pull request | Lint, tests on Python 3.11–3.13 with a 90% coverage gate, offline end-to-end demo, mutation smoke test |
| `live-check.yml` | daily | Calls every board in `config/example.yaml` and the latest HN thread, and fails if an API has changed |
| `daily-digest.yml` | daily | Runs your search and emails the digest |

The digest never prints job details to the Actions log, because logs on a
public repo are public. There's a test for that.

## Project layout

```text
src/job_radar/
  sources/        one parser per source (greenhouse, lever, ashby, hackernews)
  onboarding.py   `add-company`: careers URL -> config entry
  matching.py     whole-word term matching
  scoring.py      exclusions and scoring
  dedupe.py       merges the same role posted in several cities
  state.py        remembers which jobs you've already seen
  pipeline.py     fetch → exclude → de-duplicate → score → mark new
  digest.py       Markdown and HTML output
  notify.py       email over SMTP
  cli.py          `run`, `check-config` and `add-company`
tests/
  unit/ contract/ integration/ live/ fixtures/
scripts/
  mutation_smoke.py   proves the tests catch known bugs
  record_fixtures.py  saves real responses to compare with fixtures
```

## Acknowledgements

Inspired by a job-scraping tool shared by a former colleague. job-radar is a
rewrite with its own design and a test suite built around the bugs that review
turned up.

## License

MIT
