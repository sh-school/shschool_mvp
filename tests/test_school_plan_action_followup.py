"""متابعةُ إجراءات الخطة: التصنيف والتسجيلُ الشهري و«إجراءاتي» واللوحة (W-20261210-002)."""

import datetime as dt
import json
from datetime import date

import pytest
from django.urls import reverse
from django.utils import timezone

from core.models import AuditLog
from quality.models import (
    ExecutorMapping,
    SchoolPlanAction,
    SchoolPlanActionMonth,
)
from quality.school_plan_action_status import classify, first_month
from quality.school_plans_selectors import has_plan_work_this_year
from tests.test_school_plan_actions import (  # noqa: F401 — مثبّتاتٌ تُستعمل بالاسم
    _book,
    _clean_cache,
    _import,
    _row,
    people,
    plan,
    plans,
)
from tests.visual_snapshots import FIXED_NOW

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

NOTE = "ملاحظة اختبارية سرية"
# عامُ خطّة الاختبار 2025-2026 (من تقويم المدرسة)؛ الإدخالُ في أكتوبر 2025 والجاري أكتوبر ما لم تُنقل.
SEP, OCT, NOV, DEC, JAN = (date(2025, 9, 1), date(2025, 10, 1), date(2025, 11, 1),
                           date(2025, 12, 1), date(2026, 1, 1))  # fmt: skip


def _move_to(monkeypatch, year, month, day=15):
    now = dt.datetime(year, month, day, 9, 0, tzinfo=FIXED_NOW.tzinfo)
    monkeypatch.setattr(timezone, "now", lambda: now)


def _slot(plan, number, month):
    return SchoolPlanActionMonth.objects.get(action__plan=plan, action__number=number, month=month)


def _followup(plan, month=None):
    url = reverse("school_plan_actions_followup", args=[plan.pk])
    return f"{url}?month={month:%Y-%m}" if month else url


def _data(*pairs):
    data = {}
    for slot, status, note in pairs:
        data[f"status_{slot.pk}"] = status
        data[f"note_{slot.pk}"] = note
    return data


@pytest.fixture
def imported(plan, people, monkeypatch):
    assert plan.academic_year == "2025-2026"  # الثوابتُ أعلاه مبنيةٌ على هذا العام
    _move_to(monkeypatch, 2025, 10, 7)  # وقتُ الإدخال داخل أشهر العام لا بعد نهايته
    _import(plan, people["owner"], [_row("1.1", "طوال العام"), _row("1.2", "طوال العام")])
    return plan


# ── التصنيف ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("month", "status", "expected"),
    [
        (SEP, "", None),  # قبل شهر الإدخال
        (SEP, "not_done", None),
        (OCT, "", "late"),  # شهر الإدخال نفسه وقد مضى
        (OCT, "not_done", "late"),
        (OCT, "done", None),
        (OCT, "ongoing", None),
        (NOV, "", "due"),  # الشهر الجاري
        (NOV, "not_done", None),
        (NOV, "done", None),
        (DEC, "", None),  # مستقبلي
        (DEC, "not_done", None),
    ],
)
def test_classify_by_entry_month(month, status, expected):
    assert classify(month, status, OCT, NOV) == expected


def test_first_month_is_local_month_start():
    # 23:30 بتوقيت UTC في 30 سبتمبر = 02:30 أكتوبر بتوقيت قطر
    stamp = dt.datetime(2025, 9, 30, 23, 30, tzinfo=dt.UTC)
    assert first_month(stamp) == OCT


# ── التسجيل الشهري ──────────────────────────────────────────────


def test_owner_saves_statuses_and_notes(imported, people, client_as):
    first, second = _slot(imported, "1.1", OCT), _slot(imported, "1.2", OCT)
    client = client_as(people["owner"])
    assert client.get(_followup(imported, OCT)).status_code == 200
    resp = client.post(
        _followup(imported, OCT), _data((first, "done", NOTE), (second, "not_done", ""))
    )
    assert resp.status_code == 302 and resp["Location"] == _followup(imported, OCT)
    first.refresh_from_db()
    second.refresh_from_db()
    assert (first.status, first.note, first.updated_by) == ("done", NOTE, people["owner"])
    assert second.status == "not_done"


@pytest.mark.parametrize("who", ["principal", "admin", "teacher", "academic"])
def test_only_the_owner_can_record(imported, people, client_as, who):
    slot = _slot(imported, "1.1", OCT)
    client = client_as(people[who])
    assert client.get(_followup(imported, OCT)).status_code == 403
    assert client.post(_followup(imported, OCT), _data((slot, "done", ""))).status_code == 403
    slot.refresh_from_db()
    assert slot.status == ""


def test_out_of_gate_plan_is_404(plans, imported, people, client_as):
    client = client_as(people["principal"])
    assert client.get(_followup(plans["gifted"])).status_code == 404


def test_future_month_is_rejected_and_revert_allowed(imported, people, client_as):
    client = client_as(people["owner"])
    future = _slot(imported, "1.1", DEC)
    resp = client.post(_followup(imported, DEC), _data((future, "done", "")), follow=True)
    future.refresh_from_db()
    assert future.status == "" and "خارج الأشهر المتاحة" in resp.content.decode()
    slot = _slot(imported, "1.1", OCT)
    client.post(_followup(imported, OCT), _data((slot, "done", "")))
    client.post(_followup(imported, OCT), _data((slot, "", "")))
    slot.refresh_from_db()
    assert slot.status == ""


def test_same_form_twice_writes_nothing_second_time(imported, people):
    from quality import school_plan_action_followup_services as followup

    slot = _slot(imported, "1.1", OCT)
    entries = {str(slot.pk): ("done", NOTE)}
    assert followup.record_month(imported, people["owner"], OCT, entries) == 1
    stamp = SchoolPlanActionMonth.objects.get(pk=slot.pk).updated_at
    assert followup.record_month(imported, people["owner"], OCT, entries) == 0
    assert SchoolPlanActionMonth.objects.get(pk=slot.pk).updated_at == stamp


def _other_plan_slot(plans, owner, month):
    other = plans["gifted"]
    action = SchoolPlanAction.objects.create(
        school=other.school, plan=other, goal_text="هدف", number="9.9", text="إجراء آخر",
        executor_text="منفذ", timing_text="أكتوبر", row_order=1, created_by=owner, updated_by=owner,
    )  # fmt: skip
    return SchoolPlanActionMonth.objects.create(
        school=other.school, action=action, month=month, created_by=owner, updated_by=owner
    )


def test_foreign_slot_id_rejects_whole_request(plans, imported, people, client_as):
    foreign = _other_plan_slot(plans, people["owner"], OCT)
    mine = _slot(imported, "1.1", OCT)
    client = client_as(people["owner"])
    client.post(_followup(imported, OCT), _data((mine, "done", ""), (foreign, "done", "")))
    mine.refresh_from_db()
    foreign.refresh_from_db()
    assert mine.status == "" and foreign.status == ""


def test_stale_form_after_reimport_is_rejected_without_writes(imported, people, client_as):
    keep, gone = _slot(imported, "1.1", OCT), _slot(imported, "1.2", OCT)
    _import(imported, people["owner"], [_row("1.1", "طوال العام")])  # يحذف 1.2 وأشهره تبقى حيّة
    client = client_as(people["owner"])
    client.post(_followup(imported, OCT), _data((keep, "done", ""), (gone, "done", "")))
    keep.refresh_from_db()
    gone.refresh_from_db()
    assert keep.status == "" and gone.status == ""


def test_bad_status_and_long_note_reject_whole_request(imported, people, client_as):
    first, second = _slot(imported, "1.1", OCT), _slot(imported, "1.2", OCT)
    client = client_as(people["owner"])
    client.post(_followup(imported, OCT), _data((first, "done", ""), (second, "weird", "")))
    client.post(_followup(imported, OCT), _data((first, "done", "س" * 301)))
    first.refresh_from_db()
    assert first.status == ""


def test_audit_has_counts_only_and_no_note_text(imported, people, client_as):
    slot = _slot(imported, "1.1", OCT)
    client_as(people["owner"]).post(_followup(imported, OCT), _data((slot, "done", NOTE)))
    rows = AuditLog.objects.filter(object_id=str(imported.pk))
    event = next(r.changes for r in rows if r.changes.get("event") == "month_followup")
    assert event == {"event": "month_followup", "month": "2025-10-01", "changed": 1}
    assert NOTE not in json.dumps([r.changes for r in rows], ensure_ascii=False)


# ── التأخر ──────────────────────────────────────────────────────


def _cell_map(plan, user, number="1.1"):
    from quality.school_plan_actions_selectors import action_table

    table = action_table(plan, user)
    row = next(r for r in table["rows"] if r["action"].number == number)
    return {c["date"]: cell for c, cell in zip(table["columns"], row["cells"], strict=True)}


def test_months_before_entry_are_never_late(imported, people, monkeypatch):
    _move_to(monkeypatch, 2026, 1)
    cells = _cell_map(imported, people["owner"])
    assert not cells[SEP]["late"]


def test_past_blank_or_not_done_after_entry_is_late_done_and_ongoing_not(
    imported, people, monkeypatch
):
    SchoolPlanActionMonth.objects.filter(
        action__plan=imported, action__number="1.1", month=NOV
    ).update(status="done")
    SchoolPlanActionMonth.objects.filter(
        action__plan=imported, action__number="1.1", month=DEC
    ).update(status="ongoing")
    _move_to(monkeypatch, 2026, 1)
    cells = _cell_map(imported, people["owner"])
    assert cells[OCT]["late"] and not cells[NOV]["late"] and not cells[DEC]["late"]
    assert not cells[JAN]["late"]  # الجاري يستحق ولا يتأخر


def test_current_blank_month_is_due_on_board(imported, people, client_as, monkeypatch):
    _move_to(monkeypatch, 2025, 11)
    body = client_as(people["principal"]).get(reverse("school_plan_actions_board")).content.decode()
    assert "يستحق هذا الشهر" in body and "إجراء 1.1" in body


def test_detail_shows_late_badge_and_button_for_owner_only(
    imported, people, client_as, monkeypatch
):
    _move_to(monkeypatch, 2025, 12)
    url = reverse("school_plan_detail", args=[imported.pk])
    owner_body = client_as(people["owner"]).get(url).content.decode()
    assert "متأخر" in owner_body and "تسجيل المتابعة الشهرية" in owner_body
    principal_body = client_as(people["principal"]).get(url).content.decode()
    assert "متأخر" in principal_body and "تسجيل المتابعة الشهرية" not in principal_body


def test_plan_without_owner_shows_assignment_hint(imported, people, client_as):
    imported.owner = None
    imported.save(update_fields=["owner"])
    url = reverse("school_plan_detail", args=[imported.pk])
    body = client_as(people["principal"]).get(url).content.decode()
    assert "أسند صاحبًا للخطة ليسجّل متابعتها" in body


# ── اللوحة ──────────────────────────────────────────────────────


def test_board_by_section_and_403(imported, people, client_as, monkeypatch):
    _move_to(monkeypatch, 2025, 12)
    url = reverse("school_plan_actions_board")
    for who in ("principal", "academic"):
        assert imported.title in client_as(people[who]).get(url).content.decode()
    assert imported.title not in client_as(people["admin"]).get(url).content.decode()
    assert client_as(people["teacher"]).get(url).status_code == 403


def test_board_excludes_months_of_removed_action(imported, people, client_as, monkeypatch):
    _import(imported, people["owner"], [_row("1.1", "طوال العام")])  # 1.2 محذوف وأشهره حيّة
    _move_to(monkeypatch, 2025, 12)
    body = client_as(people["principal"]).get(reverse("school_plan_actions_board")).content.decode()
    assert "إجراء 1.1" in body and "إجراء 1.2" not in body


def test_board_query_count_does_not_grow_with_rows(
    imported, people, client_as, monkeypatch, django_assert_max_num_queries
):
    _move_to(monkeypatch, 2025, 12)
    client = client_as(people["principal"])
    url = reverse("school_plan_actions_board")
    _import(imported, people["owner"], [_row(f"1.{n}", "طوال العام") for n in range(3)])
    with django_assert_max_num_queries(40) as small:
        client.get(url)
    _import(imported, people["owner"], [_row(f"1.{n}", "طوال العام") for n in range(30)])
    with django_assert_max_num_queries(len(small.captured_queries)):
        client.get(url)


# ── «إجراءاتي» ──────────────────────────────────────────────────


def _link_executor(school, plan, user):
    ExecutorMapping.objects.create(
        school=school, executor_norm="منسق المادة", user=user, academic_year=plan.academic_year
    )


def test_executor_sees_own_actions_and_flag_after_import(
    school, plan, people, client_as, django_capture_on_commit_callbacks
):
    teacher, owner = people["teacher"], people["owner"]
    _link_executor(school, plan, teacher)
    assert has_plan_work_this_year(teacher) is False  # يُخزَّن الجواب
    with django_capture_on_commit_callbacks(execute=True):
        _import(plan, owner, [_row("1.1", executor="منسق المادة"), _row("1.2", executor="آخر")])
    assert has_plan_work_this_year(teacher) is True  # أُبطل المخزن عند الاستيراد
    body = client_as(teacher).get(reverse("school_plans_mine")).content.decode()
    assert "إجراء 1.1" in body and "إجراء 1.2" not in body


def test_unrelated_teacher_has_no_plan_work_and_empty_section(school, plan, people, client_as):
    _link_executor(school, plan, people["teacher"])
    _import(plan, people["owner"], [_row("1.1", executor="منسق المادة")])
    stranger = people["academic"]
    assert has_plan_work_this_year(stranger) is False
    body = client_as(stranger).get(reverse("school_plans_mine")).content.decode()
    assert "لا إجراءات مسندة إليك" in body


def test_mine_query_count_does_not_grow_with_rows(
    school, plan, people, client_as, django_assert_max_num_queries
):
    _link_executor(school, plan, people["teacher"])
    client = client_as(people["teacher"])
    url = reverse("school_plans_mine")
    _import(plan, people["owner"], [_row(f"1.{n}", executor="منسق المادة") for n in range(3)])
    with django_assert_max_num_queries(40) as small:
        client.get(url)
    rows = [_row(f"1.{n}", executor="منسق المادة") for n in range(30)]
    _import(plan, people["owner"], rows)
    with django_assert_max_num_queries(len(small.captured_queries)):
        client.get(url)
