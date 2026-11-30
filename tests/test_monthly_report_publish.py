"""[W-20261129-004] التقرير الشهري (2/2): الاعتمادُ وPDF والروابطُ وملفُّ Excel."""

import io
from datetime import date, timedelta

import pytest
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from core import capability_grants
from core.models import Membership, ParentStudentLink, StudentEnrollment
from operations.models import Subject, SubjectClassAssignment
from parents import monthly_pdf, monthly_selectors, monthly_services, tasks
from parents.models import (
    MonthlyReportCycle,
    MonthlyReportEntry,
    ParentReportBatch,
    ParentReportLink,
)
from parents.report_export import build_links_workbook

from .conftest import ClassGroupFactory, MembershipFactory, RoleFactory, UserFactory

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

NID = "29000000001"
PARENT_PHONE = "+97455000001"


@pytest.fixture(autouse=True)
def _storage(settings, tmp_path):
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": str(tmp_path)},
        },
    }


@pytest.fixture
def rendered(monkeypatch):
    """يلتقط HTML كلِّ ملفٍّ بدل محرّك PDF."""
    pages: list[str] = []

    def fake(html: str, paper_size: str = "A4") -> bytes:
        pages.append(html)
        return b"%PDF-1.4 " + str(len(pages)).encode()

    monkeypatch.setattr(monthly_pdf, "render_pdf_bytes", fake)
    return pages


@pytest.fixture
def queued(monkeypatch):
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(tasks.generate_monthly_reports, "delay", lambda *a: calls.append(a))
    return calls


def _member(school, role, **extra):
    user = UserFactory(**extra)
    MembershipFactory(user=user, school=school, role=RoleFactory(school=school, name=role))
    return user


@pytest.fixture
def world(school):
    teacher = _member(school, "teacher", full_name="معلم المادة")
    officer = _member(school, "teacher", full_name="مسؤول التقرير")
    principal = _member(school, "principal", full_name="مدير الاختبار")
    school.principal = principal
    school.save(update_fields=["principal"])
    vice = _member(school, "vice_academic", full_name="نائب الاختبار")
    capability_grants.grant(
        user=officer,
        capability=monthly_selectors.CAPABILITY,
        by=principal,
        reason="تكليف التقرير الشهري",
    )
    group = ClassGroupFactory(school=school, grade="G7", section="1")
    subjects = []
    for name in ("الرياضيات", "العلوم"):
        subject = Subject.objects.create(school=school, name_ar=name)
        SubjectClassAssignment.objects.create(
            school=school,
            class_group=group,
            subject=subject,
            teacher=teacher,
            weekly_periods=3,
            academic_year=monthly_selectors.academic_year_for_school(school),
        )
        subjects.append(subject)
    student = _member(school, "student", full_name="سالم الاختباري", national_id=NID)
    StudentEnrollment.objects.create(student=student, class_group=group)
    parent = _member(school, "parent", national_id="29000000005", phone=PARENT_PHONE)
    ParentStudentLink.objects.create(school=school, parent=parent, student=student)
    cycle = MonthlyReportCycle.objects.create(
        school=school,
        month=date(2027, 1, 1),
        period_line="شهر الاختبار",
        closes_at=timezone.now() + timedelta(days=3),
        closed_at=timezone.now(),
    )
    # الرياضياتُ مرصودةٌ والعلومُ لا.
    MonthlyReportEntry.objects.create(
        school=school,
        cycle=cycle,
        student=student,
        class_group=group,
        subject=subjects[0],
        academic="weak",
        behavior="uncommitted_passive",
        notes=["absent"],
    )
    return {
        "school": school,
        "teacher": teacher,
        "officer": officer,
        "principal": principal,
        "vice": vice,
        "group": group,
        "student": student,
        "cycle": cycle,
    }


def _approve(client, world, capture, **data):
    client.force_login(world["officer"])
    url = reverse("monthly_report_approve", args=[world["cycle"].pk])
    with capture(execute=True):
        response = client.post(url, data)
    world["cycle"].refresh_from_db()
    return response


def _generate(world):
    return tasks.generate_monthly_reports(str(world["cycle"].pk), str(world["school"].pk))


def test_no_generation_before_approval(
    client, world, rendered, queued, django_capture_on_commit_callbacks
):
    cycle = world["cycle"]
    assert _generate(world) == 0
    with pytest.raises(monthly_services.MonthlyReportError):
        monthly_services.generate_reports(cycle)

    # نواقصُ بلا إقرارٍ: لا اعتماد.
    _approve(client, world, django_capture_on_commit_callbacks)
    assert cycle.approved_at is None
    # الدورةُ المفتوحةُ لا تُعتمد.
    MonthlyReportCycle.objects.filter(pk=cycle.pk).update(closed_at=None)
    _approve(client, world, django_capture_on_commit_callbacks, ack_missing="1")
    assert cycle.approved_at is None
    assert not queued and not rendered and not ParentReportLink.objects.exists()

    MonthlyReportCycle.objects.filter(pk=cycle.pk).update(closed_at=timezone.now())
    _approve(client, world, django_capture_on_commit_callbacks, ack_missing="1")
    assert cycle.approved_at is not None
    assert queued == [(str(cycle.pk), str(world["school"].pk))]


def test_review_shows_missing_and_preview(client, world):
    cycle = world["cycle"]
    client.force_login(world["officer"])
    page = client.get(reverse("monthly_report_review", args=[cycle.pk]))
    assert page.status_code == 200
    assert "العلوم" in page.content.decode()
    preview = client.get(
        reverse("monthly_report_preview", args=[cycle.pk]), {"student": world["student"].pk}
    )
    assert preview.status_code == 200
    assert "سالم الاختباري" in preview.content.decode()


def test_report_content_without_national_id(
    client, world, rendered, queued, django_capture_on_commit_callbacks
):
    _approve(client, world, django_capture_on_commit_callbacks, ack_missing="1")
    assert _generate(world) == 1
    html = rendered[0]
    assert NID not in html
    for text in (
        "سالم الاختباري",
        world["school"].name,
        "التقدير الأكاديمي العام",
        "1.0 من 5",
        "—",
        "غياب ابنكم متكرر ويؤثر في تحصيله، نرجو مراجعة المدرسة لمعرفة السبب ومعالجته.",
        "نرجو متابعة مذاكرة ابنكم في: الرياضيات.",
        "النائب الأكاديمي",
        "مدير المدرسة",
        "ولي الأمر",
    ):
        assert text in html
    assert 'class="cell-danger">غير ملتزم وغير مشارك' in html
    assert "المؤشر" not in html and "رأي مربي الصف" not in html


def test_signer_names_under_titles_and_parent_box_blank(
    client, world, rendered, queued, django_capture_on_commit_callbacks
):
    _approve(client, world, django_capture_on_commit_callbacks, ack_missing="1")
    assert _generate(world) == 1
    html = rendered[0]
    assert "النائب الأكاديمي<br>أ. نائب الاختبار</div>" in html
    assert "مدير المدرسة<br>أ. مدير الاختبار</div>" in html
    # خانةُ ولي الأمر: مسمًّى ومساحةٌ وخطٌّ فقط.
    parent = html.index('<div class="sig-title">ولي الأمر</div>')
    assert "أ. " not in html[parent : html.index('class="sig-line"', parent)]


def test_missing_signer_keeps_blank_box_and_generation_succeeds(
    client, world, rendered, queued, django_capture_on_commit_callbacks
):
    world["school"].principal = None
    world["school"].save(update_fields=["principal"])
    Membership.objects.filter(user=world["vice"]).update(is_active=False)
    _approve(client, world, django_capture_on_commit_callbacks, ack_missing="1")
    assert _generate(world) == 1
    html = rendered[0]
    assert "النائب الأكاديمي</div>" in html
    assert "مدير المدرسة</div>" in html
    assert "أ. مدير" not in html and "أ. نائب" not in html


def test_oldest_active_vice_academic_is_chosen(world):
    school = world["school"]
    later = _member(school, "vice_academic", full_name="نائب لاحق")
    Membership.objects.filter(user=later).update(joined_at=date(2026, 12, 1))
    Membership.objects.filter(user=world["vice"]).update(joined_at=date(2026, 9, 1))
    assert monthly_pdf.signers_for(school) == monthly_pdf.Signers("مدير الاختبار", "نائب الاختبار")


def test_signer_lookup_does_not_grow_with_students(
    client, world, rendered, queued, django_capture_on_commit_callbacks
):
    def membership_reads(context) -> int:
        return sum("core_membership" in query["sql"] for query in context.captured_queries)

    _approve(client, world, django_capture_on_commit_callbacks, ack_missing="1")
    with CaptureQueriesContext(connection) as one:
        assert _generate(world) == 1
    for national_id in ("29000000002", "29000000003"):
        student = _member(
            world["school"], "student", full_name=f"طالب {national_id}", national_id=national_id
        )
        StudentEnrollment.objects.create(student=student, class_group=world["group"])
    with CaptureQueriesContext(connection) as three:
        assert _generate(world) == 3
    assert membership_reads(one) == membership_reads(three)


def test_regeneration_keeps_one_link_per_student(
    client, world, rendered, queued, django_capture_on_commit_callbacks
):
    _approve(client, world, django_capture_on_commit_callbacks, ack_missing="1")
    _generate(world)
    first = ParentReportLink.objects.get()
    _approve(client, world, django_capture_on_commit_callbacks, ack_missing="1")
    _generate(world)
    again = ParentReportLink.objects.get()
    assert (again.pk, again.token) == (first.pk, first.token)
    assert again.file_sha256 != first.file_sha256
    assert ParentReportBatch.objects.count() == 1

    # إعادةُ الفتح تُسقط الاعتمادَ وتُبقي الدفعة.
    closes = f"{timezone.localtime() + timedelta(days=2):%Y-%m-%dT%H:%M}"
    monthly_services.reopen_cycle(world["cycle"], closes)
    assert world["cycle"].approved_at is None
    assert world["cycle"].batch is not None
    assert _generate(world) == 0


def test_xlsx_for_officer_only_with_cycle_month(
    client, world, rendered, queued, django_capture_on_commit_callbacks
):
    _approve(client, world, django_capture_on_commit_callbacks, ack_missing="1")
    url = reverse("monthly_report_xlsx", args=[world["cycle"].pk])
    assert client.post(url).status_code == 404  # قبل اكتمال التوليد
    _generate(world)

    for key in ("teacher", "principal"):
        client.force_login(world[key])
        assert client.post(url).status_code == 403

    client.force_login(world["officer"])
    response = client.post(url)
    assert response.status_code == 200
    book = load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == [f"الصف {g}" for g in range(7, 13)] + ["بلا هاتف"]
    name, _section, phone, link, message = (c.value for c in book["الصف 7"][2])
    assert (name, phone) == ("سالم الاختباري", PARENT_PHONE.removeprefix("+"))
    assert ParentReportLink.objects.get().token in link
    assert "تقرير أداء ابنكم لشهر يناير 2027" in message


def test_old_batches_stay_november_2026(school):
    # الصفوفُ القائمة تُملأ من افتراض العمود لحظةَ إضافته، ثم يُسقط الافتراض.
    out = io.StringIO()
    call_command("sqlmigrate", "parents", "0006", stdout=out)
    sql = out.getvalue()
    assert """ADD COLUMN "report_month" date DEFAULT '2026-11-01'""" in sql
    assert 'ALTER COLUMN "report_month" DROP DEFAULT' in sql

    batch = ParentReportBatch.objects.create(school=school, title="دفعة بلا شهر")
    assert batch.report_month is None
    workbook, rows = build_links_workbook(batch, lambda token: token)
    assert rows == 0 and workbook.sheetnames


def test_real_pdf_is_one_page(world):
    pypdf = pytest.importorskip("pypdf")
    lines = [
        monthly_pdf.SubjectLine(f"مادة {i}", "weak", "uncommitted_passive", ("sleeping", "absent"))
        for i in range(14)
    ]
    report = monthly_pdf.StudentReport(world["student"].pk, "سالم الاختباري", "7-1", lines)
    try:
        import weasyprint  # noqa: F401
    except (ImportError, OSError):
        pytest.skip("محرّكُ WeasyPrint غير متاح على هذا الجهاز")
    data = monthly_pdf.report_pdf(world["cycle"], report)
    assert len(pypdf.PdfReader(io.BytesIO(data)).pages) == 1
