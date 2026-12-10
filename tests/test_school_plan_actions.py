"""إجراءاتُ الخطة: ترجمةُ التوقيت والاستيرادُ والقالبُ والصلاحياتُ والعرض (W-20261210-001)."""

import io
from datetime import date

import openpyxl
import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from core.academic_calendar import academic_year_for_school
from core.models import AuditLog
from quality import school_plan_actions_services as services
from quality import school_plans_services as plan_services
from quality.models import (
    ExecutorMapping,
    SchoolPlan,
    SchoolPlanAction,
    SchoolPlanActionMonth,
    SchoolPlanFile,
)
from quality.school_plan_timing import TimingError, months_for, year_months
from tests.conftest import MembershipFactory, RoleFactory, UserFactory

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

Y1 = "2026-2027"
Y2 = "2027-2028"
HEADERS = ["م", "الهدف", "رقم الإجراء", "الإجراء", "المنفذ", "توقيت التنفيذ", "مؤشر التنفيذ"]
ALL = [(9, 0), (10, 0), (11, 0), (12, 0), (1, 1), (2, 1), (3, 1), (4, 1), (5, 1), (6, 1)]


def _dates(year, pairs):
    first = int(year[:4])
    return [date(first + shift, month, 1) for month, shift in pairs]


# ── ترجمة التوقيت ───────────────────────────────────────────────


@pytest.mark.parametrize("year", [Y1, Y2])
def test_four_phrases_translate_with_years_taken_from_the_academic_year(year):
    assert months_for("طوال العام الدراسي", year) == _dates(year, ALL)
    assert months_for("طوال العام", year) == _dates(year, ALL)
    assert months_for("نصف سنوي", year) == _dates(year, [(12, 0), (6, 1)])
    assert months_for("ربع سنوي بعد كل اختبار", year) == _dates(
        year, [(10, 0), (1, 1), (3, 1), (6, 1)]
    )
    assert months_for("ربع سنوي قبل كل اختبار", year) == _dates(
        year, [(10, 0), (12, 0), (2, 1), (5, 1)]
    )
    assert year_months(year) == _dates(year, ALL)


def test_april_spellings_are_one_month():
    expected = [date(2027, 4, 1)]
    assert months_for("ابريل", Y1) == months_for("إبريل", Y1) == months_for("أبريل", Y1) == expected


def test_conjunction_waw_and_no_split_inside_words():
    both = [date(2026, 9, 1), date(2027, 1, 1)]
    assert months_for("سبتمبر و يناير", Y1) == both
    assert months_for("سبتمبر ويناير", Y1) == both
    assert months_for("مايو", Y1) == [date(2027, 5, 1)]
    assert months_for("يونيو، مايو - مايو", Y1) == [date(2027, 5, 1), date(2027, 6, 1)]


def test_matching_year_accepted_and_conflicting_rejected():
    assert months_for("سبتمبر 2026", Y1) == [date(2026, 9, 1)]
    assert months_for("طوال العام 2026-2027", Y1) == _dates(Y1, ALL)
    with pytest.raises(TimingError):
        months_for("سبتمبر 2027", Y1)
    with pytest.raises(TimingError):
        months_for("نصف سنوي 2025/2026", Y1)


@pytest.mark.parametrize("text", ["يوليو", "أغسطس", "كلام غريب", "", "   ", "سبتمبر شيء"])
def test_unknown_timing_rejected(text):
    with pytest.raises(TimingError):
        months_for(text, Y1)


# ── أدوات الاختبار ──────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _clean_cache():
    cache.clear()
    yield
    cache.clear()


def _member(school, role, name):
    user = UserFactory(full_name=name)
    MembershipFactory(user=user, school=school, role=RoleFactory(school=school, name=role))
    return user


@pytest.fixture
def people(school):
    return {
        "principal": _member(school, "principal", "مدير اختباري"),
        "academic": _member(school, "vice_academic", "نائب أكاديمي اختباري"),
        "admin": _member(school, "vice_admin", "نائب إداري اختباري"),
        "owner": _member(school, "teacher", "صاحب خطة اختباري"),
        "teacher": _member(school, "teacher", "معلم اختباري"),
    }


@pytest.fixture
def plans(school):
    year = academic_year_for_school(school)
    plan_services.ensure_year_plans(school, year)
    return {p.code: p for p in SchoolPlan.objects.filter(school=school, academic_year=year)}


@pytest.fixture
def plan(plans, people):
    chosen = plans["academic_achievement"]
    chosen.owner = people["owner"]
    chosen.save(update_fields=["owner"])
    return chosen


def _book(rows, headers=None, name="a.xlsx"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(HEADERS if headers is None else headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return SimpleUploadedFile(name, buf.getvalue())


def _row(number, timing="نصف سنوي", goal="هدف اختباري", seq="1", executor="منسق المادة"):
    return [seq, goal, number, f"إجراء {number}", executor, timing, "مؤشر"]


def _import(plan, user, rows, **kw):
    return services.import_actions(plan, user, _book(rows, **kw))


def _errors(plan, user, upload):
    with pytest.raises(services.ActionsImportError) as caught:
        services.import_actions(plan, user, upload)
    return caught.value.errors


def _live(plan):
    return SchoolPlanAction.objects.filter(plan=plan)


# ── الاستيراد ───────────────────────────────────────────────────


def test_valid_file_creates_rows_and_blank_months(plan, people):
    result = _import(plan, people["owner"], [_row("1.1"), _row("1.2", "طوال العام")])
    assert (result.created, result.updated, result.restored, result.removed) == (2, 0, 0, 0)
    first, second = _live(plan).order_by("row_order")
    assert first.months.count() == 2 and second.months.count() == 10
    assert set(SchoolPlanActionMonth.objects.values_list("status", flat=True)) == {""}


def test_merged_cells_inherit_goal_and_seq(plan, people):
    rows = [_row("1.1"), ["", "", "1.2", "ب", "منسق", "نصف سنوي", ""], _row("2.1", seq="2")]
    _import(plan, people["owner"], rows)
    second = _live(plan).get(number="1.2")
    assert (second.goal_seq, second.goal_text) == ("1", "هدف اختباري")
    assert _live(plan).get(number="2.1").goal_seq == "2"


def test_missing_cell_and_duplicate_reject_the_whole_file_with_line_numbers(plan, people):
    bad = [_row("1.1"), _row("1.2"), _row("1.1"), ["1", "هدف", "1.3", "", "منسق", "نصف سنوي", ""]]
    errors = _errors(plan, people["owner"], _book(bad))
    assert "السطر 4: رقم الإجراء: مكرر في السطور 2، 4" in errors
    assert "السطر 2: رقم الإجراء: مكرر في السطور 2، 4" in errors
    assert "السطر 5: الإجراء: مطلوب" in errors
    assert _live(plan).count() == 0 and SchoolPlanActionMonth.objects.count() == 0


def test_bad_timing_reports_line(plan, people):
    errors = _errors(plan, people["owner"], _book([_row("1.1", "يوليو")]))
    assert errors[0].startswith("السطر 2: توقيت التنفيذ: توقيت غير معروف")


def test_missing_required_column_is_one_error_naming_it(plan, people):
    headers = [h for h in HEADERS if h != "المنفذ"]
    book = _book([], headers=headers)
    assert _errors(plan, people["owner"], book) == ["عمود إلزامي غائب: المنفذ"]


def test_column_order_is_free_and_extra_columns_ignored(plan, people):
    headers = ["المتابعة", *reversed(HEADERS)]
    row = ["x", *reversed(_row("1.1"))]
    _import(plan, people["owner"], [row], headers=headers)
    action = _live(plan).get()
    assert (action.number, action.executor_text) == ("1.1", "منسق المادة")


@pytest.mark.parametrize("name", ["a.xlsm", "a.csv"])
def test_wrong_extensions_rejected(plan, people, name):
    errors = _errors(plan, people["owner"], _book([_row("1.1")], name=name))
    assert "xlsx" in errors[0] and _live(plan).count() == 0


def test_no_pk_signature_and_oversize_rejected(plan, people):
    fake = SimpleUploadedFile("a.xlsx", b"not a zip at all")
    assert "تعذّرت" in _errors(plan, people["owner"], fake)[0]
    junk = SimpleUploadedFile("a.xlsx", b"PK" + b"0" * 50)
    assert "تعذّرت" in _errors(plan, people["owner"], junk)[0]
    big = SimpleUploadedFile("a.xlsx", b"PK" + b"0" * (services.MAX_FILE_BYTES + 1))
    assert "أكبر" in _errors(plan, people["owner"], big)[0]


def test_row_limit(plan, people):
    rows = [_row(str(n)) for n in range(1, services.MAX_ROWS + 2)]
    assert "الحدّ" in _errors(plan, people["owner"], _book(rows))[0]


def test_reupload_is_idempotent_and_keeps_recorded_month(plan, people):
    rows = [_row("1.1"), _row("1.2")]
    _import(plan, people["owner"], rows)
    month = SchoolPlanActionMonth.objects.filter(action__number="1.1").first()
    month.status, month.note = "done", "ملاحظة"
    month.save()
    stamp = list(SchoolPlanAction.objects.order_by("number").values_list("updated_at", flat=True))
    result = _import(plan, people["owner"], rows)
    assert (result.created, result.updated, result.restored, result.removed) == (0, 0, 0, 0)
    month.refresh_from_db()
    assert (month.status, month.note) == ("done", "ملاحظة")
    assert stamp == list(
        SchoolPlanAction.objects.order_by("number").values_list("updated_at", flat=True)
    )


def test_a_then_b_then_a_restores_with_status_and_created_at(plan, people):
    user = people["owner"]
    a = [_row("1.1", "نصف سنوي"), _row("1.2", "نصف سنوي")]
    b = [_row("1.1", "ديسمبر")]
    _import(plan, user, a)
    kept = SchoolPlanActionMonth.all_objects.get(
        action__number="1.2", month=date(int(plan.academic_year[:4]), 12, 1)
    )
    kept.status = "ongoing"
    kept.save()
    born = SchoolPlanAction.objects.get(number="1.2").created_at
    gone = _import(plan, user, b)
    assert gone.removed == 1 and _live(plan).count() == 1
    assert SchoolPlanActionMonth.objects.filter(action__number="1.1").count() == 1
    back = _import(plan, user, a)
    assert (back.created, back.restored, back.removed) == (0, 1, 0)
    restored = SchoolPlanAction.objects.get(number="1.2")
    assert restored.created_at == born and not restored.is_deleted
    kept.refresh_from_db()
    assert kept.status == "ongoing" and not kept.is_deleted
    assert SchoolPlanActionMonth.objects.filter(action__number="1.1").count() == 2
    assert SchoolPlanAction.all_objects.filter(plan=plan).count() == 2


def test_executor_match_ignores_hamza_and_conflicts(plan, people, school):
    year = plan.academic_year
    ExecutorMapping.objects.create(
        school=school, executor_norm="أمين المخزن", user=people["teacher"], academic_year=year
    )
    ExecutorMapping.objects.create(
        school=school, executor_norm="منسق المادة", user=None, academic_year=year
    )
    rows = [
        _row("1.1", executor="امين المخزن"),
        _row("1.2", executor="منسق المادة"),
        _row("1.3", executor="امين المخزن الاول"),
    ]
    _import(plan, people["owner"], rows)
    assert _live(plan).get(number="1.1").executor_user == people["teacher"]
    assert _live(plan).get(number="1.2").executor_user is None
    assert _live(plan).get(number="1.3").executor_user is None
    assert _live(plan).get(number="1.1").executor_text == "امين المخزن"


def test_import_keeps_status_files_and_logs_no_text(plan, people):
    before = SchoolPlanFile.objects.count()
    _import(plan, people["owner"], [_row("1.1", executor="اسم منفذ سري")])
    plan.refresh_from_db()
    assert plan.status == "not_uploaded" and SchoolPlanFile.objects.count() == before
    entry = AuditLog.objects.filter(object_id=str(plan.pk)).latest("pk")
    assert entry.changes["event"] == "actions_import"
    dumped = str(entry.changes) + str(entry.object_repr)
    assert "سري" not in dumped and "إجراء" not in dumped and "هدف" not in dumped


# ── القالب والصلاحيات والعرض ─────────────────────────────────────


def _url(name, plan):
    return reverse(name, args=[plan.pk])


def test_template_is_rtl_with_seven_columns(plan, people, client_as):
    resp = client_as(people["principal"]).get(_url("school_plan_actions_template", plan))
    assert resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(resp.content))
    assert wb.sheetnames == ["الإجراءات", "التوقيت"]
    assert all(ws.sheet_view.rightToLeft for ws in wb.worksheets)
    assert [c.value for c in wb["الإجراءات"][1]] == HEADERS
    assert wb["الإجراءات"].max_row == 1


@pytest.mark.parametrize("who", ["principal", "academic", "owner"])
def test_allowed_roles_import_and_download_template(plan, people, client_as, who):
    client = client_as(people[who])
    assert client.get(_url("school_plan_actions_template", plan)).status_code == 200
    resp = client.post(_url("school_plan_actions_import", plan), {"file": _book([_row("1.1")])})
    assert resp.status_code == 302 and _live(plan).count() == 1


@pytest.mark.parametrize("who", ["admin", "teacher"])
def test_other_roles_get_403(plan, people, client_as, who):
    client = client_as(people[who])
    assert client.get(_url("school_plan_actions_template", plan)).status_code == 403
    resp = client.post(_url("school_plan_actions_import", plan), {"file": _book([_row("1.1")])})
    assert resp.status_code == 403 and _live(plan).count() == 0


def test_out_of_gate_plan_is_404_and_get_import_is_405(plans, plan, people, client_as):
    other = plans["gifted"]
    client = client_as(people["principal"])
    assert client.get(_url("school_plan_actions_template", other)).status_code == 404
    post = client.post(_url("school_plan_actions_import", other), {"file": _book([_row("1.1")])})
    assert post.status_code == 404
    assert client.get(_url("school_plan_actions_import", plan)).status_code == 405


def test_detail_shows_table_only_for_gate_plan(plan, plans, people, client_as):
    _import(plan, people["owner"], [_row("1.1")])
    client = client_as(people["principal"])
    body = client.get(_url("school_plan_detail", plan)).content.decode()
    assert "إجراءات الخطة" in body and "إجراء 1.1" in body and "لم يُسجَّل" in body
    other = client.get(_url("school_plan_detail", plans["gifted"])).content.decode()
    assert "إجراءات الخطة" not in other


def test_detail_query_count_does_not_grow_with_rows(
    plan, people, client_as, django_assert_max_num_queries
):
    client = client_as(people["principal"])
    url = _url("school_plan_detail", plan)
    _import(plan, people["owner"], [_row(f"1.{n}") for n in range(3)])
    with django_assert_max_num_queries(40) as small:
        client.get(url)
    _import(plan, people["owner"], [_row(f"1.{n}") for n in range(30)])
    with django_assert_max_num_queries(len(small.captured_queries)):
        client.get(url)
