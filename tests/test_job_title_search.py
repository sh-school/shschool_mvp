"""بحثٌ بالمسمّى الوظيفي في قسم الخطط (W-20261210-003)."""

import logging
from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core.models import Membership
from quality.job_title_search import title_key, titles_index
from quality.models import (
    ExecutorMapping,
    QualityCommitteeMember,
    SchoolPlan,
    SchoolPlanAction,
)
from quality.school_plan_actions_models import DONE, SchoolPlanActionMonth
from quality.school_plan_actions_selectors import executor_actions
from quality.school_plan_timing import month_label, year_months
from tests.conftest import SchoolFactory, UserFactory
from tests.test_quality_models import make_domain, make_procedure
from tests.test_school_plan_action_followup import _move_to, imported  # noqa: F401
from tests.test_school_plan_actions import (  # noqa: F401 — مثبّتاتٌ تُستعمل بالاسم
    _clean_cache,
    _import,
    _row,
    people,
    plan,
    plans,
)

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

URL = "/quality/school-plans/by-title/"
TITLE = "منسق اللغة العربية"


def _get(client_as, user, q=""):
    return client_as(user).get(URL, {"q": q} if q else {})


def _body(client_as, user, q=""):
    return _get(client_as, user, q).content.decode()


def _title(school, user, text, year="2025-2026"):
    """عضويةٌ نشطةٌ بمسمًّى رسميّ، ولجنةٌ بالمسمّى نفسه."""
    Membership.objects.filter(user=user, school=school).update(job_title=text)
    return QualityCommitteeMember.objects.create(
        school=school,
        user=user,
        job_title=text,
        responsibility="عضو",
        committee_type=QualityCommitteeMember.REVIEW,
        academic_year=year,
        is_active=True,
    )


# ── المفتاح ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("منسّق اللغة العربية", "منسق اللغه العربيه"),
        ("منسق اللغه العربيه", "منسق لغة عربية"),
        ("النائب الأكاديمي", "نائب اكاديمي"),
        ("معلم ٣", "معلم 3"),
        ("  منسق   اللغة  ", "منسق اللغة"),
    ],
)
def test_title_key_equivalences(a, b):
    assert title_key(a) == title_key(b) != ""


def test_title_key_keeps_lil_and_wal_and_synonyms_apart():
    assert title_key("للمعلمين") == "للمعلمين" and title_key("والمعلمين") == "والمعلمين"
    assert title_key("نائب المدير للشؤون الأكاديمية") != title_key("النائب الأكاديمي")
    assert title_key("   ") == ""


def test_label_is_most_frequent_then_shortest(school, people):
    for n, text in enumerate(["منسق اللغة", "منسق اللغه", "منسق اللغه"]):
        make_procedure(school, make_domain(school, f"م{n}"), executor_norm=text)
    entry = titles_index(school, ("academic",))[title_key("منسق اللغة")]
    assert entry.label == "منسق اللغه" and entry.variants == ["منسق اللغة"]


# ── الوصول ─────────────────────────────────────────────────────


def test_anonymous_redirects_and_teacher_gets_403(client, people, client_as):
    assert client.get(URL).status_code == 302
    assert _get(client_as, people["teacher"]).status_code == 403
    assert _get(client_as, people["owner"], TITLE).status_code == 403


# ── المصادر الأربعة ────────────────────────────────────────────


@pytest.fixture
def four(school, plan, people):
    """مسمًّى واحدٌ بصيغٍ مختلفةٍ في المصادر الأربعة."""
    _import(plan, people["owner"], [_row("1.1", executor=TITLE)])
    proc = make_procedure(school, make_domain(school), executor_norm="منسّق اللغه العربيه")
    _title(school, people["teacher"], "منسق لغة عربية")
    ExecutorMapping.objects.create(
        school=school, executor_norm=TITLE, user=None, academic_year=plan.academic_year
    )
    return proc


def test_principal_sees_four_sources_for_one_title(four, plan, people, client_as):
    body = _body(client_as, people["principal"], "منسق لغة عربية")
    assert plan.title in body and "إجراء 1.1" in body
    assert four.text in body
    assert people["teacher"].full_name in body  # عضوية رسمية ولجنة
    assert "بلا موظف" in body and "لجنة المراجعة الذاتية" in body
    assert "يُكتب أيضًا" in body


def test_section_isolation_for_vice_admin(four, plan, people, client_as):
    admin = _body(client_as, people["admin"], TITLE)
    assert plan.title not in admin and "إجراء 1.1" not in admin
    assert four.text in admin and people["teacher"].full_name in admin
    assert plan.title in _body(client_as, people["academic"], TITLE)


def test_other_school_and_previous_year_do_not_appear(school, four, people, client_as):
    other = SchoolFactory()
    foreign = make_procedure(other, make_domain(other), executor_norm=TITLE)
    old = make_procedure(school, make_domain(school, "قديم"), executor_norm=TITLE)
    type(old).objects.filter(pk=old.pk).update(academic_year="2024-2025")
    body = _body(client_as, people["principal"], TITLE)
    assert four.text in body and foreign.text not in body and old.text not in body


def test_deleted_and_inactive_rows_do_not_appear(school, four, plan, people, client_as):
    _import(plan, people["owner"], [_row("1.1", executor=TITLE), _row("1.2", executor=TITLE)])
    SchoolPlanAction.objects.filter(plan=plan, number="1.2").update(is_deleted=True)
    gone = UserFactory(full_name="عضو غير نشط اختباري")
    Membership.objects.create(
        user=gone,
        school=school,
        role=people["teacher"].memberships.first().role,
        is_active=False,
        job_title=TITLE,
    )
    idle = _title(school, UserFactory(full_name="عضو لجنة معطّل"), TITLE)
    QualityCommitteeMember.objects.filter(pk=idle.pk).update(is_active=False)
    body = _body(client_as, people["principal"], TITLE)
    assert "إجراء 1.1" in body and "إجراء 1.2" not in body
    assert "عضو غير نشط اختباري" not in body and "عضو لجنة معطّل" not in body
    SchoolPlan.objects.filter(pk=plan.pk).update(is_deleted=True)
    assert "إجراء 1.1" not in _body(client_as, people["principal"], TITLE)


# ── الكتابة الجزئية ────────────────────────────────────────────


def test_partial_typing_states(school, plan, people, client_as):
    make_procedure(school, make_domain(school), executor_norm="منسق المادة")
    make_procedure(school, make_domain(school, "ب"), executor_norm="منسق اللغة")
    principal = people["principal"]
    one = _body(client_as, principal, "اللغة")
    assert "يُكتب أيضًا" not in one and "إجراءات الخطة التشغيلية" in one
    many = _body(client_as, principal, "منسق")
    assert "اختر المسمى" in many and "?q=" in many
    assert "لا مسمى يطابق «zzz»" in _body(client_as, principal, "zzz")
    single = _body(client_as, principal, "م")
    assert "اختر المسمى" not in single and "لا مسمى يطابق" not in single
    assert 'maxlength="100"' in single and 'list="jtitle-list"' in single


# ── تنبيه «غير مربوط» ─────────────────────────────────────────


def test_unlinked_alert_appears_then_disappears_with_mapping(school, plan, people, client_as):
    _import(plan, people["owner"], [_row("1.1", executor=TITLE)])
    alert = "هذا المسمى غير مربوط بموظف لهذا العام"
    assert alert in _body(client_as, people["principal"], TITLE)
    ExecutorMapping.objects.create(
        school=school, executor_norm=TITLE, user=people["teacher"], academic_year=plan.academic_year
    )
    assert alert not in _body(client_as, people["principal"], TITLE)


# ── التأخر ─────────────────────────────────────────────────────


def test_late_months_counted_from_classify(imported, people, client_as, monkeypatch):  # noqa: F811
    _move_to(monkeypatch, 2025, 12)  # أكتوبر ونوفمبر مضيا بلا تسجيل
    body = _body(client_as, people["principal"], "منسق المادة")
    row = body.split("إجراء 1.1")[1].split("</tr>")[0]
    assert "لم يُسجَّل" in row and "<td>2</td>" in row


def _action_row(body, number):
    """صفُّ الإجراء في جدول الخطط كما يُعرض."""
    return body.split(f"إجراء {number}")[1].split("</tr>")[0]


def test_plan_table_has_a_column_per_academic_month(imported, people, client_as, monkeypatch):  # noqa: F811
    _move_to(monkeypatch, 2025, 12)
    body = _body(client_as, people["principal"], "منسق المادة")
    head = body.split('class="table schplan-actions-table"')[1].split("</thead>")[0]
    labels = [month_label(m) for m in year_months("2025-2026")]
    assert len(set(labels)) == 10
    positions = [head.index(f"<th>{label}</th>") for label in labels]
    assert positions == sorted(positions)
    assert "<th>أشهر متأخرة</th>" in head and "الشهر الجاري" not in head
    assert head.index("<th>أشهر متأخرة</th>") > positions[-1]


def test_late_cells_and_count_agree(imported, people, client_as, monkeypatch):  # noqa: F811
    _move_to(monkeypatch, 2025, 12)  # أكتوبر ونوفمبر مضيا بلا تسجيل، فكلٌّ منهما خانةٌ «متأخر»
    row = _action_row(_body(client_as, people["principal"], "منسق المادة"), "1.1")
    assert row.count("متأخر") == 2 and "<td>2</td>" in row


def test_done_month_is_not_late(imported, people, client_as, monkeypatch):  # noqa: F811
    SchoolPlanActionMonth.objects.filter(
        action__plan=imported, action__number="1.1", month=date(2025, 10, 1)
    ).update(status=DONE)
    _move_to(monkeypatch, 2025, 12)
    row = _action_row(_body(client_as, people["principal"], "منسق المادة"), "1.1")
    assert 'status-success">تم</span>' in row
    assert row.count("متأخر") == 1 and "<td>1</td>" in row


# ── عدد الاستعلامات والسجلات ───────────────────────────────────


def _count(client_as, user, q):
    with CaptureQueriesContext(connection) as ctx:
        assert _get(client_as, user, q).status_code == 200
    return len(ctx)


def test_query_count_is_equal_for_one_and_five_rows(school, plan, people, client_as):
    principal = people["principal"]
    domain = make_domain(school)
    _import(plan, people["owner"], [_row("1.1", executor=TITLE)])
    make_procedure(school, domain, executor_norm=TITLE)
    _title(school, people["teacher"], TITLE)
    _count(client_as, principal, TITLE)  # تسخينٌ: ما يُخزَّن في الطلب الأول لا يُحسب
    small = _count(client_as, principal, TITLE)
    _import(plan, people["owner"], [_row(f"1.{n}", executor=TITLE) for n in range(5)])
    for _ in range(4):
        make_procedure(school, domain, executor_norm=TITLE)
        _title(school, UserFactory(), TITLE)
    assert _count(client_as, principal, TITLE) == small


def test_logs_hold_neither_query_nor_names(four, people, client_as, caplog):
    caplog.set_level(logging.DEBUG)
    _body(client_as, people["principal"], "منسق لغة عربية")
    text = caplog.text
    assert "منسق" not in text and people["teacher"].full_name not in text


# ── executor_actions بعد استخراج الـqueryset ───────────────────


def test_executor_actions_still_scopes_to_the_linked_user(school, plan, people):
    ExecutorMapping.objects.create(
        school=school, executor_norm=TITLE, user=people["teacher"], academic_year=plan.academic_year
    )
    _import(plan, people["owner"], [_row("1.1", executor=TITLE), _row("1.2", executor="آخر")])
    rows = executor_actions(school, people["teacher"])["rows"]
    assert [r["action"].number for r in rows] == ["1.1"]


def test_link_from_board_page(people, client_as):
    board = client_as(people["principal"]).get(reverse("school_plans_board")).content.decode()
    assert reverse("school_plans_by_title") in board
