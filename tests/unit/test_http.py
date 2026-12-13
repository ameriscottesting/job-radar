import pytest
import requests

from job_radar.http import FetchError, RequestsClient


class FakeResponse:
    def __init__(self, status=200, payload=None, json_error=False):
        self.status_code = status
        self._payload = payload
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    """Returns queued responses (or raises queued exceptions) in order."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.headers = {}
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params, timeout))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def client_with(*outcomes, retries=2):
    sleeps = []
    session = FakeSession(*outcomes)
    client = RequestsClient(retries=retries, backoff=1, session=session, sleep=sleeps.append)
    return client, session, sleeps


def test_returns_json_and_passes_params_and_timeout():
    client, session, _ = client_with(FakeResponse(payload={"jobs": []}))
    assert client.get_json("https://x.test/a", params={"content": "true"}) == {"jobs": []}
    assert session.calls == [("https://x.test/a", {"content": "true"}, 20.0)]
    assert session.headers["User-Agent"].startswith("job-radar/")


def test_retries_transient_errors_with_backoff():
    client, session, sleeps = client_with(
        FakeResponse(503), requests.ConnectionError("reset"), FakeResponse(payload=[1])
    )
    assert client.get_json("https://x.test") == [1]
    assert len(session.calls) == 3
    assert sleeps == [1, 2]


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_does_not_retry_client_errors(status):
    client, session, sleeps = client_with(FakeResponse(status))
    with pytest.raises(FetchError, match=f"HTTP {status}"):
        client.get_json("https://x.test")
    assert len(session.calls) == 1
    assert sleeps == []


def test_gives_up_after_the_retry_budget():
    client, session, _ = client_with(*[FakeResponse(502)] * 3)
    with pytest.raises(FetchError, match="HTTP 502"):
        client.get_json("https://x.test")
    assert len(session.calls) == 3


def test_network_errors_are_reported_without_leaking_details():
    client, _, _ = client_with(requests.Timeout("secret detail"), retries=0)
    with pytest.raises(FetchError, match="network error: Timeout") as info:
        client.get_json("https://x.test")
    assert "secret detail" not in str(info.value)


def test_non_json_body_is_a_fetch_error():
    client, _, _ = client_with(FakeResponse(json_error=True))
    with pytest.raises(FetchError, match="did not return JSON"):
        client.get_json("https://x.test")


class TestFixtureClient:
    def test_serves_files_by_ats_and_board(self, fixture_client):
        payload = fixture_client.get_json("https://api.ashbyhq.com/posting-api/job-board/initech")
        assert payload["apiVersion"] == "1"

    def test_greenhouse_board_is_taken_from_the_path(self, fixture_client):
        payload = fixture_client.get_json("https://boards-api.greenhouse.io/v1/boards/acme/jobs")
        assert "jobs" in payload

    def test_missing_fixture_behaves_like_a_404(self, fixture_client):
        with pytest.raises(FetchError, match="HTTP 404"):
            fixture_client.get_json("https://api.lever.co/v0/postings/nobody")

    def test_unknown_host_is_rejected(self, fixture_client):
        with pytest.raises(FetchError, match="no fixture host"):
            fixture_client.get_json("https://example.com/jobs")


def test_get_text_returns_the_page_body():
    response = FakeResponse()
    response.text = "<html>jobs</html>"
    client, _, _ = client_with(response)
    assert client.get_text("https://acme.example/careers") == "<html>jobs</html>"
