"""سجلّ الخطط المدرسية: القائمةُ والصلاحياتُ ودورةُ الحالة والملف (W-20261204-004)."""

import re

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from core.academic_calendar import academic_year_for_school
from core.models import AuditLog, Department
from notifications.models import InAppNotification
from quality import school_plans_services as services
from quality.models import SchoolPlan, SchoolPlanFile
from quality.school_plans_catalog import PLAN_KINDS, SINGLE_CODES
from quality.school_plans_selectors import owns_plan_this_year
from tests.conftest import MembershipFactory, RoleFactory, UserFactory

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]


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
        "owner": _member(school, "storekeeper", "أمين مخزن اختباري"),
        "teacher": _member(school, "teacher", "معلم اختباري"),
    }


@pytest.fixture
def plans(school):
    Department.objects.create(school=school, name="الرياضيات", code="math")
    year = academic_year_for_school(school)
    services.ensure_year_plans(school, year)
    return {p.code: p for p in SchoolPlan.objects.filter(school=school, academic_year=year)}


def _pdf(name="plan.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4\n%test\n%%EOF", content_type="application/pdf")


def _post(client, user, name, plan, **data):
    client.force_login(user)
    return client.post(reverse(name, args=[plan.pk]), data)


def _upload(client, user, plan, upload=None):
    return _post(client, user, "school_plan_upload", plan, file=upload or _pdf())


def _status(plan):
    plan.refresh_from_db()
    return plan.status


def test_catalog_has_19_single_plans_plus_one_per_active_department(school):
    assert len(SINGLE_CODES) == 19 and len(PLAN_KINDS) == 20
    head = _member(school, "coordinator", "منسق اختباري")
    Department.objects.create(school=school, name="العلوم", code="sci", head=head)
    Department.objects.create(school=school, name="القديم", code="old", is_active=False)
    year = academic_year_for_school(school)
    services.ensure_year_plans(school, year)
    assert SchoolPlan.objects.filter(school=school).count() == 20
    assert SchoolPlan.objects.get(school=school, code="department").owner == head


def test_ensure_year_plans_is_idempotent_and_keeps_owner(school, people, plans):
    plan = plans["gifted"]
    plan.owner = people["teacher"]
    plan.save(update_fields=["owner"])
    services.ensure_year_plans(school, plan.academic_year)
    assert SchoolPlan.objects.filter(school=school).count() == 20
    plan.refresh_from_db()
    assert plan.owner == people["teacher"]


def test_principal_sees_and_manages_both_sections(client_as, people, plans):
    client = client_as(people["principal"])
    page = client.get(reverse("school_plans_board"))
    body = page.content.decode()
    assert page.status_code == 200
    assert "خطة أمين المخزن" in body and "خطة التحصيل الأكاديمي" in body
    assert "خطط الأقسام الأكاديمية" in body and "الرياضيات" in body
    for code in ("storekeeper", "gifted"):
        assert _upload(client, people["principal"], plans[code]).status_code == 302
        assert _status(plans[code]) == "uploaded"
        _post(client, people["principal"], "school_plan_approve", plans[code])
        assert _status(plans[code]) == "approved"


@pytest.mark.parametrize(
    ("vice", "mine", "other"),
    [("academic", "gifted", "storekeeper"), ("admin", "storekeeper", "gifted")],
)
def test_each_vice_manages_own_section_only(client, people, plans, vice, mine, other):
    principal, user = people["principal"], people[vice]
    _upload(client, principal, plans[other])
    version = SchoolPlanFile.objects.get(plan=plans[other])
    client.force_login(user)
    board = client.get(reverse("school_plans_board")).content.decode()
    assert plans[mine].title in board and plans[other].title not in board
    assert client.get(reverse("school_plan_detail", args=[plans[other].pk])).status_code == 403
    download = reverse("school_plan_download", args=[plans[other].pk, version.pk])
    assert client.get(download).status_code == 403
    for name in ("upload", "approve", "return", "assign"):
        response = _post(client, user, f"school_plan_{name}", plans[other], reason="سبب")
        assert response.status_code == 403
    assert _status(plans[other]) == "uploaded"
    _upload(client, user, plans[mine])
    _post(client, user, "school_plan_approve", plans[mine])
    assert _status(plans[mine]) == "approved"


def test_owner_uploads_and_downloads_own_plan_only(
    client, people, plans, django_capture_on_commit_callbacks
):
    owner, plan = people["owner"], plans["storekeeper"]
    assert owns_plan_this_year(owner) is False
    with django_capture_on_commit_callbacks(execute=True):
        _post(client, people["admin"], "school_plan_assign", plan, owner=str(owner.pk))
    assert owns_plan_this_year(owner) is True  # أُبطل المخزَّن عند الإسناد
    client.force_login(owner)
    page = client.get(reverse("school_plans_mine"))
    assert page.status_code == 200 and "خطة أمين المخزن" in page.content.decode()
    assert reverse("school_plans_mine") in page.content.decode()
    assert _upload(client, owner, plan).status_code == 302
    version = SchoolPlanFile.objects.get(plan=plan)
    assert "plan.pdf" not in version.file.name
    response = client.get(reverse("school_plan_download", args=[plan.pk, version.pk]))
    assert response.status_code == 200 and "attachment" in response["Content-Disposition"]
    assert b"".join(response.streaming_content).startswith(b"%PDF")
    events = [row.changes["event"] for row in AuditLog.objects.filter(object_id=str(plan.pk))]
    assert {"assign", "upload", "download"} <= set(events)
    assert _upload(client, owner, plans["gifted"]).status_code == 403
    assert client.get(reverse("school_plan_detail", args=[plans["gifted"].pk])).status_code == 403
    assert client.get(reverse("school_plans_board")).status_code == 403
    assert _post(client, owner, "school_plan_approve", plan).status_code == 403


def test_teacher_without_plan_is_refused(client, people, plans):
    client.force_login(people["teacher"])
    assert client.get(reverse("school_plans_board")).status_code == 403
    assert client.get(reverse("school_plan_detail", args=[plans["gifted"].pk])).status_code == 403
    assert "لا خطط مسندة إليك" in client.get(reverse("school_plans_mine")).content.decode()


@pytest.mark.parametrize(("vice", "code"), [("academic", "vice_academic"), ("admin", "vice_admin")])
def test_vice_plans_are_approved_by_the_principal_only(client, people, plans, vice, code):
    plan = plans[code]
    _upload(client, people[vice], plan)
    for name in ("school_plan_approve", "school_plan_return"):
        assert _post(client, people[vice], name, plan, reason="سبب").status_code == 403
    assert _status(plan) == "uploaded"
    _post(client, people["principal"], "school_plan_approve", plan)
    assert _status(plan) == "approved"


def test_nobody_approves_a_plan_they_own(client, people, plans):
    plan = plans["gifted"]
    plan.owner = people["principal"]
    plan.save(update_fields=["owner"])
    _upload(client, people["principal"], plan)
    assert _post(client, people["principal"], "school_plan_approve", plan).status_code == 403


def test_status_cycle_reason_required_and_repeat_approval_has_no_effect(
    client, people, plans, django_capture_on_commit_callbacks
):
    principal, owner, plan = people["principal"], people["owner"], plans["storekeeper"]
    plan.owner = owner
    plan.save(update_fields=["owner"])
    _post(client, principal, "school_plan_approve", plan)
    assert _status(plan) == "not_uploaded"
    with django_capture_on_commit_callbacks(execute=True):
        _upload(client, owner, plan)
    detail = reverse("school_plan_detail", args=[plan.pk])
    waiting = InAppNotification.objects.filter(title="خطة مدرسية بانتظار الاعتماد")
    assert set(waiting.values_list("user_id", flat=True)) == {principal.pk, people["admin"].pk}
    assert set(waiting.values_list("related_url", flat=True)) == {detail}

    _post(client, principal, "school_plan_return", plan, reason="   ")
    assert _status(plan) == "uploaded"
    with django_capture_on_commit_callbacks(execute=True):
        _post(client, principal, "school_plan_return", plan, reason="أكمل الجدول", version="1")
    assert _status(plan) == "returned" and plan.return_reason == "أكمل الجدول"
    assert InAppNotification.objects.filter(user=owner, title="أُعيدت خطتك للتعديل").exists()

    _upload(client, owner, plan)
    assert _status(plan) == "uploaded" and plan.return_reason == ""
    # قرارٌ على نسخةٍ قديمة يُرفض
    _post(client, principal, "school_plan_approve", plan, version="1")
    assert _status(plan) == "uploaded"
    with django_capture_on_commit_callbacks(execute=True):
        _post(client, principal, "school_plan_approve", plan, version="2")
        _post(client, principal, "school_plan_approve", plan, version="2")
    assert _status(plan) == "approved" and plan.reviewer == principal
    assert InAppNotification.objects.filter(user=owner, title="اعتُمدت خطتك").count() == 1
    events = [row.changes["event"] for row in AuditLog.objects.filter(object_id=str(plan.pk))]
    assert events.count("approve") == 1 and events.count("upload") == 2 and "return" in events

    _upload(client, owner, plan)
    assert _status(plan) == "uploaded"
    flags = dict(SchoolPlanFile.objects.filter(plan=plan).values_list("version", "is_approved"))
    assert flags == {1: False, 2: True, 3: False}


@pytest.mark.parametrize(
    ("name", "body"),
    [("p.html", b"<html></html>"), ("p.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>")],
)
def test_html_and_svg_are_rejected(client, people, plans, name, body):
    plan = plans["gifted"]
    _upload(client, people["principal"], plan, SimpleUploadedFile(name, body))
    assert _status(plan) == "not_uploaded"
    assert not SchoolPlanFile.objects.filter(plan=plan).exists()


def test_disabled_department_plan_stays_only_with_a_file(client, school, people, plans):
    Department.objects.filter(school=school).update(is_active=False)
    client.force_login(people["principal"])
    assert "الرياضيات" not in client.get(reverse("school_plans_board")).content.decode()
    _upload(client, people["principal"], plans["department"])
    assert "الرياضيات" in client.get(reverse("school_plans_board")).content.decode()


def test_board_query_count_does_not_grow_with_rows(
    client, school, people, plans, django_assert_max_num_queries
):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    client.force_login(people["principal"])
    url = reverse("school_plans_board")
    client.get(url)
    with CaptureQueriesContext(connection) as before:
        client.get(url)
    # يُقرأ العددُ فورًا: كلُّ طلبٍ لاحقٍ يصفّر سجلَّ الاستعلامات فيصير الأساسُ صفرًا.
    baseline = len(before)
    assert baseline > 0
    for index in range(5):
        Department.objects.create(school=school, name=f"قسم {index}", code=f"d{index}")
    for plan in SchoolPlan.objects.filter(school=school):
        plan.owner = people["teacher"]
        plan.save(update_fields=["owner"])
    client.get(url)
    with django_assert_max_num_queries(baseline):
        client.get(url)


@pytest.mark.parametrize(
    "url_name", ["school_plans_board", "school_plans_mine", "school_plan_detail"]
)
def test_pages_scroll_vertically_and_do_not_clip_cards(client, people, plans, url_name):
    """رفضُ المعاينة: نمطُ `page-noscroll` يكمش البطاقاتِ المتعدّدةَ فتُقصّ صفوفُها بلا تمرير.

    يُفحص صنفُ `<main>` وحدَه: نصُّ `page-noscroll` موجودٌ في سكربت القالب الأساس لكلّ صفحة.
    """
    plan = plans["gifted"]
    client.force_login(people["principal"])
    args = [plan.pk] if url_name == "school_plan_detail" else []
    response = client.get(reverse(url_name, args=args))
    assert response.status_code == 200
    main = re.search(r'<main id="main-content" class="([^"]*)"', response.content.decode())
    assert main is not None
    assert "page-noscroll" not in main.group(1).split()


def test_board_places_both_sections_side_by_side(client, people, plans):
    client.force_login(people["principal"])
    html = client.get(reverse("school_plans_board")).content.decode()
    assert html.count('class="ui-grid-2 schplan-cols"') == 1
    grid = html.index('class="ui-grid-2 schplan-cols"')
    assert html[grid : html.index("</main>")].count("<table") == 2
