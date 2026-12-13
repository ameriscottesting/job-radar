import json
import logging
from datetime import date, timedelta

from job_radar.state import SeenStore

DAY = date(2026, 12, 12)


def test_first_sighting_is_new_then_not(tmp_path):
    store = SeenStore(tmp_path / "seen.json")
    assert store.record(["a", "b"], DAY) == {"a", "b"}
    assert store.record(["a", "b", "c"], DAY + timedelta(days=1)) == {"c"}


def test_state_survives_a_save_and_reload(tmp_path):
    path = tmp_path / "nested" / "seen.json"
    first = SeenStore(path)
    first.record(["a"], DAY)
    first.save()

    second = SeenStore(path)
    assert "a" in second
    assert second.record(["a"], DAY + timedelta(days=1)) == set()


def test_jobs_not_seen_for_the_retention_period_are_forgotten(tmp_path):
    store = SeenStore(tmp_path / "seen.json", retention_days=30)
    store.record(["old", "kept"], DAY)
    store.record(["kept"], DAY + timedelta(days=20))
    store.record([], DAY + timedelta(days=31))
    assert "old" not in store
    assert "kept" in store
    # A reposted role counts as new again.
    assert store.record(["old"], DAY + timedelta(days=32)) == {"old"}


def test_corrupt_file_is_ignored_with_a_warning(tmp_path, caplog):
    path = tmp_path / "seen.json"
    path.write_text("{not json", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        store = SeenStore(path)
    assert len(store) == 0
    assert "ignoring unreadable" in caplog.text


def test_wrong_shape_file_is_ignored(tmp_path):
    path = tmp_path / "seen.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert len(SeenStore(path)) == 0


def test_malformed_entries_are_dropped_but_good_ones_kept(tmp_path):
    path = tmp_path / "seen.json"
    path.write_text(
        json.dumps(
            {
                "good": {"first_seen": "2026-12-01", "last_seen": "2026-12-10"},
                "bad-date": {"first_seen": "yesterday", "last_seen": "2026-12-10"},
                "not-a-dict": "2026-12-10",
                "number-date": {"first_seen": 20261201, "last_seen": "2026-12-10"},
            }
        ),
        encoding="utf-8",
    )
    store = SeenStore(path)
    assert "good" in store
    assert len(store) == 1


def test_no_path_means_memory_only(tmp_path):
    store = SeenStore(None)
    store.record(["a"], DAY)
    store.save()  # nothing to write, must not fail
    assert list(tmp_path.iterdir()) == []


def test_save_leaves_no_temp_file(tmp_path):
    store = SeenStore(tmp_path / "seen.json")
    store.record(["a"], DAY)
    store.save()
    assert [p.name for p in tmp_path.iterdir()] == ["seen.json"]
