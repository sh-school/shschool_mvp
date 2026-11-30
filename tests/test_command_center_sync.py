"""[COMMAND-CENTER] لوحةُ «مزامنةُ الخارطة» (MAE-11): طلباتٌ دُمجت ولم يُذكر رقمُها في أيّ بندٍ — أرقامٌ فقط في اللوحة، والقائمةُ بالأمر."""

import io
import time
from collections.abc import Callable
from typing import Any

import pytest
from django.core.cache import cache
from django.core.management import call_command

from command_center import collectors, contract
from command_center.collectors import github, sync
from command_center.management.commands import roadmap_unsynced
from roadmap.models import RoadmapItem

pytestmark = pytest.mark.django_db

NOW = 1_799_312_400.0
HOUR = 3600


@pytest.fixture(autouse=True)
def _clean_cache():
    cache.clear()
    yield
    cache.clear()


def _panel():
    return next(p for p in contract.read_panels() if p["key"] == "sync")


def _iso(hours_before_now):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - hours_before_now * HOUR))


def _pull(number, hours_ago, login="dev", kind="User", merged=True, **extra):
    return {
        "number": number,
        "merged_at": _iso(hours_ago) if merged else None,
        "user": {"login": login, "type": kind},
        **extra,
    }


def _item(code, **fields):
    return RoadmapItem.objects.create(code=code, lane="ops", title=code, **fields)


def _fetch(payload):
    return lambda path, reduce: reduce(payload)


def test_the_panel_is_registered_and_collected_remotely():
    assert "sync" in collectors.REMOTE
    assert any(p.key == "sync" for p in contract.PANELS)


def test_the_reducer_keeps_numbers_and_times_only_and_skips_bots_and_unmerged():
    payload = [
        _pull(10, 5, title="سرٌّ لا يُخزَّن", body="نصّ"),
        _pull(11, 5, login="dependabot[bot]", kind="Bot"),
        _pull(12, 5, merged=False),
        _pull(13, 7, login="x[bot]", kind="User"),
        "تالف",
    ]
    summary = sync.reduce_merged(payload)
    assert [n for n, _ in summary["prs"]] == [10]
    assert "سرّ" not in str(summary)
    assert sync.reduce_merged({"message": "x"}) is None
    assert sync.reduce_merged([_pull(n, 1) for n in range(100, 200)])["full"] is True


def test_only_the_pr_field_counts_as_synced_with_word_boundaries():
    _item("A-1", pr="#732, #733")
    _item("A-2", note="أُغلق بـ#737 و(#742)، وليس #5 ولا a#99999999")
    _item("A-3", ref="طلب #800")
    known = sync.synced_numbers()
    assert known == {732, 733}


def test_mentions_in_note_and_ref_are_tracked_apart_from_synced():
    _item("A-1", pr="#732")
    _item("A-2", note="أُغلق بـ#737 و(#742)، وليس #5 ولا a#99999999")
    _item("A-3", ref="طلب #800")
    mentioned = sync.mentioned_numbers()
    assert {732, 737, 742, 800} <= mentioned
    assert 5 not in mentioned


def test_the_queue_is_ordered_oldest_first_and_excludes_known():
    prs = [[3, NOW - HOUR], [1, NOW - 9 * HOUR], [2, NOW - 4 * HOUR]]
    assert sync.unsynced(prs, {2}) == [(1, NOW - 9 * HOUR), (3, NOW - HOUR)]


def test_everything_synced_is_green(monkeypatch):
    _item("A-1", pr="#10, #11")
    monkeypatch.setattr(github, "fetch", _fetch([_pull(10, 50), _pull(11, 5)]))
    sync.collect(NOW)
    panel = _panel()
    assert panel["status"] == contract.OK and panel["gauge"] == 100
    assert panel["headline"] == "كلُّ المدموج مُزامَنٌ في حقل الطلب"


def test_a_fresh_unsynced_pull_is_within_grace_and_green(monkeypatch):
    monkeypatch.setattr(github, "fetch", _fetch([_pull(10, 3), _pull(11, 23)]))
    sync.collect(NOW)
    panel = _panel()
    assert panel["status"] == contract.OK
    assert {"label": "مدموجٌ لم يُزامَن", "value": "2"} in panel["metrics"]
    assert {"label": "متأخّرٌ فوق 24 س", "value": "0"} in panel["metrics"]


def test_a_pull_past_24_hours_without_a_pr_field_match_turns_amber(monkeypatch):
    monkeypatch.setattr(github, "fetch", _fetch([_pull(10, 25)]))
    sync.collect(NOW)
    panel = _panel()
    assert panel["status"] == contract.WARN
    assert {"label": "متأخّرٌ فوق 24 س", "value": "1"} in panel["metrics"]


def test_a_pull_mentioned_only_in_a_note_is_still_unsynced_and_counted_apart(monkeypatch):
    _item("A-1", note="أُغلق بـ#10")
    monkeypatch.setattr(github, "fetch", _fetch([_pull(10, 40)]))
    sync.collect(NOW)
    panel = _panel()
    assert panel["status"] == contract.WARN
    assert {"label": "مذكورٌ في ملاحظةٍ فقط", "value": "1"} in panel["metrics"]


def test_an_old_unsynced_pull_turns_the_panel_amber_never_red(monkeypatch):
    _item("A-1", pr="#11")
    monkeypatch.setattr(github, "fetch", _fetch([_pull(10, 40), _pull(11, 5), _pull(12, 2)]))
    sync.collect(NOW)
    panel = _panel()
    assert panel["status"] == contract.WARN
    assert panel["headline"] == "2 طلباً دُمج ولم يُزامَن"
    assert {"label": "متأخّرٌ فوق 24 س", "value": "1"} in panel["metrics"]
    assert panel["gauge"] == pytest.approx(100 / 3, abs=1)


def test_no_pull_number_or_text_reaches_the_panel(monkeypatch):
    monkeypatch.setattr(github, "fetch", _fetch([_pull(98765, 50, title="سرّ", body="نص")]))
    sync.collect(NOW)
    shown = str(_panel())
    assert "98765" not in shown and "سرّ" not in shown


def test_a_failed_fetch_keeps_the_last_state_and_flags_the_panel(monkeypatch):
    monkeypatch.setattr(github, "fetch", lambda path, reduce: None)
    sync.collect(NOW)
    assert _panel()["ok"] is False


def test_the_command_lists_the_numbers_for_the_roadmap_session(monkeypatch):
    _item("A-1", pr="#11")
    monkeypatch.setattr(github, "fetch", _fetch([_pull(10, 40), _pull(11, 5), _pull(12, 2)]))
    monkeypatch.setattr(roadmap_unsynced.Command, "now", lambda self: NOW)
    out = io.StringIO()
    call_command("roadmap_unsynced", stdout=out)
    text = out.getvalue()
    assert "#10" in text and "#12" in text and "#11" not in text
    assert "متأخّر" in text and "ضمن المهلة" in text
    assert text.index("#10") < text.index("#12")  # الأقدمُ أوّلاً


def test_the_command_flags_numbers_mentioned_only_in_a_note(monkeypatch):
    _item("A-1", note="أُغلق بـ#10")
    monkeypatch.setattr(github, "fetch", _fetch([_pull(10, 40), _pull(12, 2)]))
    monkeypatch.setattr(roadmap_unsynced.Command, "now", lambda self: NOW)
    out = io.StringIO()
    call_command("roadmap_unsynced", stdout=out)
    lines = {
        ln.split("—")[0].strip(): ln
        for ln in out.getvalue().splitlines()
        if ln.strip().startswith("#")
    }
    assert "مذكورٌ في ملاحظةٍ فقط" in lines["#10"]
    assert "مذكورٌ في ملاحظةٍ فقط" not in lines["#12"]


def test_the_command_says_so_when_everything_is_synced(monkeypatch):
    _item("A-1", pr="#10")
    monkeypatch.setattr(github, "fetch", _fetch([_pull(10, 40)]))
    out = io.StringIO()
    call_command("roadmap_unsynced", stdout=out)
    assert "كلُّ المدموج مُزامَنٌ" in out.getvalue()


# ── هجراتُ الخارطة المستثناة (W-20261130-012) ──────────────────────────
# ملفّاتٌ اصطناعيّة: أسماءُ مساراتٍ فقط، بلا بياناتٍ شخصيّة.
MIGRATION = [{"filename": "roadmap/migrations/0100_x.py"}, {"filename": "tests/test_roadmap_x.py"}]
OTHER = [{"filename": "roadmap/migrations/0101_y.py"}, {"filename": "command_center/x.py"}]


def _routed(
    pulls: list[dict[str, Any]],
    files: dict[int, list[dict[str, Any]]],
    calls: list[str] | None = None,
) -> Callable[[str, Callable[[Any], Any]], Any]:
    """جلبٌ موجَّهٌ بالمسار: `pulls` لقائمة المدموج، وملفّاتُ كلِّ رقمٍ من `files` — غيابُ الرقم = عطلُ الجلب (None)."""

    def fetch(path: str, reduce: Callable[[Any], Any]) -> Any:
        if calls is not None:
            calls.append(path)
        if "/files" in path:
            payload = files.get(int(path.split("/")[1]))
            return None if payload is None else reduce(payload)
        return reduce(pulls)

    return fetch


def test_the_files_reducer_marks_only_pulls_made_of_migration_and_test_files():
    assert sync.reduce_files(MIGRATION) == {"migration_only": True}
    assert sync.reduce_files(OTHER) == {"migration_only": False}
    assert sync.reduce_files([]) == {"migration_only": False}
    assert sync.reduce_files([{"filename": "tests/t.py"}] * 100) == {"migration_only": False}
    assert sync.reduce_files([{"filename": "x.py"}, "تالف"]) is None
    assert sync.reduce_files({"message": "x"}) is None
    assert "roadmap/migrations" not in str(sync.reduce_files(MIGRATION))


def test_a_migration_only_pull_is_excluded_and_counted_apart(monkeypatch):
    pulls = [_pull(10, 40), _pull(11, 5), _pull(12, 30)]
    monkeypatch.setattr(github, "fetch", _routed(pulls, {10: MIGRATION, 11: OTHER, 12: MIGRATION}))
    sync.collect(NOW)
    panel = _panel()
    assert panel["status"] == contract.OK
    assert {"label": "مدموجٌ لم يُزامَن", "value": "1"} in panel["metrics"]
    assert {"label": "هجراتُ خارطةٍ مستثناة", "value": "2"} in panel["metrics"]
    assert {"label": "متأخّرٌ فوق 24 س", "value": "0"} in panel["metrics"]


def test_a_pull_touching_any_other_file_stays_counted_even_when_old(monkeypatch):
    monkeypatch.setattr(github, "fetch", _routed([_pull(10, 40)], {10: OTHER}))
    sync.collect(NOW)
    panel = _panel()
    assert panel["status"] == contract.WARN
    assert {"label": "مدموجٌ لم يُزامَن", "value": "1"} in panel["metrics"]
    assert {"label": "هجراتُ خارطةٍ مستثناة", "value": "0"} in panel["metrics"]


def test_a_failed_files_fetch_keeps_the_pull_counted_and_is_retried_not_cached(monkeypatch):
    files: dict[int, list[dict[str, Any]]] = {}
    monkeypatch.setattr(github, "fetch", _routed([_pull(10, 40)], files))
    sync.collect(NOW)
    assert {"label": "مدموجٌ لم يُزامَن", "value": "1"} in _panel()["metrics"]
    files[10] = MIGRATION  # الجلبُ يعود سليماً: الحكمُ لم يُحفظ عند العطل
    sync.collect(NOW)
    assert {"label": "مدموجٌ لم يُزامَن", "value": "0"} in _panel()["metrics"]


def test_the_files_verdict_is_fetched_once_per_pull_number(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(github, "fetch", _routed([_pull(10, 40)], {10: MIGRATION}, calls))
    sync.collect(NOW)
    sync.collect(NOW)
    assert [c for c in calls if "/files" in c] == ["pulls/10/files?per_page=100"]


def test_the_command_leaves_migration_pulls_out_of_the_list(monkeypatch):
    monkeypatch.setattr(
        github, "fetch", _routed([_pull(10, 40), _pull(12, 2)], {10: MIGRATION, 12: OTHER})
    )
    monkeypatch.setattr(roadmap_unsynced.Command, "now", lambda self: NOW)
    out = io.StringIO()
    call_command("roadmap_unsynced", stdout=out)
    text = out.getvalue()
    assert "#10" not in text and "#12" in text
    assert "استُثني 1" in text
