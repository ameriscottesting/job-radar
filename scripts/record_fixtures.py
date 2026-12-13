"""Save trimmed copies of real board responses, to compare with the test fixtures.

The fixtures in tests/fixtures are small, hand-made responses that follow each
ATS's documented format, with tricky cases added on purpose. Run this now and
then to capture what the real APIs return today and spot any differences:

    python scripts/record_fixtures.py greenhouse:stripe lever:palantir ashby:openai

Responses are written to recorded/ (git-ignored), keeping the first few jobs.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from job_radar.http import RequestsClient
from job_radar.sources import ashby, greenhouse, lever

ENDPOINTS = {
    "greenhouse": (greenhouse.URL, {"content": "true"}),
    "lever": (lever.URL, {"mode": "json"}),
    "ashby": (ashby.URL, {"includeCompensation": "true"}),
}
KEEP = 3


def main(targets: list[str]) -> int:
    if not targets:
        print(__doc__)
        return 1
    out_dir = Path("recorded")
    out_dir.mkdir(exist_ok=True)
    client = RequestsClient()
    for target in targets:
        ats, _, board = target.partition(":")
        if ats not in ENDPOINTS or not board:
            print(f"skipping '{target}': use <ats>:<board>, e.g. greenhouse:stripe")
            continue
        url, params = ENDPOINTS[ats]
        payload = client.get_json(url.format(board=board), params=params)
        if isinstance(payload, list):
            payload = payload[:KEEP]
        elif isinstance(payload, dict) and isinstance(payload.get("jobs"), list):
            payload["jobs"] = payload["jobs"][:KEEP]
        path = out_dir / f"{ats}_{board}.json"
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"saved {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
