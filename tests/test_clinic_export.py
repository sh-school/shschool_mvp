"""التقريرُ الشهريّ للعيادة Excel (W-20261020-032): ترتيبُ الخدمات، المجاميع، الإخفاءُ، النطاقُ، القدرةُ المستقلّة، وخلوُّه من الهويّات."""

import datetime as dt
from io import BytesIO

import pytest
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from clinic import choices
from clinic import export as ce
from clinic.models import ClinicVisit
from core.capabilities.access import has_capability
from core.exports import registry
from core.exports.runner import run_job
from core.models import AuditLog, ExportJob

pytestmark = pytest.mark.django_db


def _visit(school, student, nurse, when, **kw):
    v = ClinicVisit.objects.create(
        school=school, student=student, nurse=nurse, reason="سرٌّ سريريّ", **kw
    )
    ClinicVisit.objects.filter(pk=v.pk).update(visit_date=when)
    return v


def _in_month(day=10):
    return timezone.make_aware(dt.datetime(2026, 9, day, 9, 0))


def test_service_rows_follow_the_owner_order_and_large_totals_are_exact(
    school, student_user, nurse_user
):
    student_user.nationality = "قطري"
    student_user.save()
    for _ in range(7):
        _visit(school, student_user, nurse_user, _in_month(), service_code="bandage")
    counts = ce.monthly_counts(school, 2026, 9)
    rows = ce.service_rows(counts)
    assert [r[1] for r in rows] == [label for _c, label, _g in choices.SERVICES]
    first = rows[0]
    assert first[2:] == (7, 0, 7)
    assert counts["total"] == 7


def test_small_counts_and_small_service_totals_are_suppressed(school, student_user, nurse_user):
    for _ in range(3):
        _visit(school, student_user, nurse_user, _in_month(), service_code="insulin")
    counts = ce.monthly_counts(school, 2026, 9)
    row = next(r for r in ce.service_rows(counts) if r[1] == "إنسولين")
    assert row[3] == ce.SUPPRESSED and row[4] == ce.SUPPRESSED


def test_secondary_suppression_blocks_inference_by_subtraction():
    assert ce._shown_group([3, 7, 10]) == [ce.SUPPRESSED, ce.SUPPRESSED, 10]
    assert ce._shown_group([3, 0, 3]) == [ce.SUPPRESSED, 0, ce.SUPPRESSED]
    assert ce._shown_group([6, 7, 13]) == [6, 7, 13]
    assert ce._shown_group([3, 2, 5]) == [ce.SUPPRESSED, ce.SUPPRESSED, 5]


def test_dashboard_sections_hide_the_smallest_visible_when_one_is_hidden(
    school, student_user, nurse_user
):
    for _ in range(3):
        _visit(school, student_user, nurse_user, _in_month(), service_code="insulin")
    for _ in range(8):
        _visit(school, student_user, nurse_user, _in_month(), service_code="bandage")
    rows = ce.dashboard_rows(ce.monthly_counts(school, 2026, 9))
    groups = [v for sec, _l, v in rows if sec == "مجموعة الخدمة"]
    assert groups.count(ce.SUPPRESSED) >= 2


def test_other_months_and_other_schools_are_excluded(school, student_user, nurse_user):
    _visit(
        school,
        student_user,
        nurse_user,
        timezone.make_aware(dt.datetime(2026, 8, 31, 23)),
        service_code="bandage",
    )
    _visit(
        school,
        student_user,
        nurse_user,
        timezone.make_aware(dt.datetime(2026, 10, 1, 1)),
        service_code="bandage",
    )
    assert ce.monthly_counts(school, 2026, 9)["total"] == 0


def test_workbook_has_two_sheets_and_no_identity_or_free_text(school, student_user, nurse_user):
    _visit(
        school,
        student_user,
        nurse_user,
        _in_month(),
        service_code="bandage",
        complaint_code="headache",
    )
    wb = load_workbook(BytesIO(ce.build_workbook(school, 2026, 9)))
    assert wb.sheetnames == ["السجل", "اللوحة"]
    text = " ".join(
        str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None
    )
    for forbidden in (student_user.full_name, nurse_user.full_name, "سرٌّ سريريّ"):
        assert forbidden not in text


def test_export_kind_is_registered_behind_its_own_capability():
    assert registry.get("clinic.monthly_xlsx").capability == "clinic.export"


def test_export_capability_is_independent_of_read_access(nurse_user, teacher_user):
    assert has_capability(nurse_user, "clinic.export")
    assert not has_capability(teacher_user, "clinic.export")


def test_export_capability_is_for_nurse_and_principal_only():
    """قرارُ المالك: تصديرُ العيادة للممرضة والمدير فقط — لا نائبَ إداريّ."""
    from core.capabilities import registry as caps

    assert caps()["clinic.export"].roles == {"nurse", "principal"}


def test_builder_returns_audit_row_count(school, student_user, nurse_user):
    _visit(school, student_user, nurse_user, _in_month(), service_code="bandage")
    res = ce.build_monthly_export(school, nurse_user, {"year": "2026", "month": "9"})
    assert res.rows == 1 and res.object_id == "2026-09" and not res.full_national_id


def test_visits_kinds_are_registered_behind_the_screen_capability():
    """سجلُّ الزيارات بقدرةِ الشاشة نفسِها `clinic.access` — لا قدرةَ التصدير الشهريّ."""
    assert registry.get("clinic.visits_xlsx").capability == "clinic.access"
    assert registry.get("clinic.visits_pdf").capability == "clinic.access"


def test_visits_export_rows_match_the_screen_filters_and_leak_no_identity(
    school, student_user, nurse_user
):
    from django.http import QueryDict

    from clinic.selectors import visits_for

    for day in (9, 10, 12, 13):
        when = timezone.make_aware(dt.datetime(2026, 9, day, 12, 0))
        _visit(school, student_user, nurse_user, when, is_sent_home=day == 12, temperature="38.5")
    params = QueryDict("date_from=2026-09-10&date_to=2026-09-12")

    screen = list(visits_for(school, params))
    rows = ce.visit_rows(nurse_user, params)
    assert len(screen) == len(rows) == 2
    assert sorted(r["visit_at"] for r in rows) == ["10/09/2026 12:00", "12/09/2026 12:00"]
    assert {r["sent_home"] for r in rows} == {"نعم", "لا"}

    xlsx = registry.get("clinic.visits_xlsx").build(school, nurse_user, params)
    assert xlsx.rows == 2
    text = " ".join(
        str(c.value)
        for ws in load_workbook(BytesIO(xlsx.content))
        for row in ws.iter_rows()
        for c in row
        if c.value is not None
    )
    assert "10/09/2026 12:00" in text and "13/09/2026" not in text
    # سطرُ «صدر بواسطة» من العقد المركزيّ تدقيقٌ للمُصدِّر (الممرّضة هنا) — لا بيانَ طالب، فلا يُمنع.
    assert "صدر بواسطة" in text
    for forbidden in (student_user.full_name, "سرٌّ سريريّ"):
        assert forbidden not in text

    pdf = registry.get("clinic.visits_pdf").build(school, nurse_user, params)
    assert pdf.content.startswith(b"%PDF") and pdf.rows == 2


def test_pdf_kind_shares_the_export_capability():
    assert registry.get("clinic.monthly_pdf").capability == "clinic.export"


def test_monthly_pdf_is_landscape_with_confidentiality_and_manager_approval(
    school, student_user, nurse_user
):
    from django.template.loader import render_to_string
    from weasyprint import HTML

    _visit(school, student_user, nurse_user, _in_month(), service_code="bandage")
    res = ce.build_monthly_pdf(school, nurse_user, {"year": "2026", "month": "9"})
    assert res.content.startswith(b"%PDF") and res.content_type == "application/pdf"
    assert res.rows == 1 and res.object_id == "2026-09"

    html = render_to_string(
        "reports/clinic_monthly.html",
        {
            "school": school,
            "month_label": "سبتمبر 2026",
            "total": 1,
            "uncoded": 0,
            "service_rows": ce.service_rows(ce.monthly_counts(school, 2026, 9)),
            "dashboard_rows": [],
            "exported_by": "-",
            "exporter_role_ar": "-",
            "export_datetime": "-",
            "academic_year": "-",
        },
    )
    page = HTML(string=html).render().pages[0]
    assert page.width > page.height
    assert "سرّي" in html and "اعتماد مدير المدرسة" in html
    assert student_user.full_name not in html


# ── العرض الرفيع للتقرير الشهريّ على شاشة الإحصاءات (W-20261130-006: CLN-09 وCLN-14) ──
# الأرقام الاصطناعيّة وحدها في هذا الملف؛ والشهرُ يُمرَّر صراحةً فلا يقرأ الاختبارُ اليوم.
MONTHLY_ROUTES = [
    ("clinic:monthly_export_xlsx", "clinic.monthly_xlsx", ce.XLSX_TYPE, b"PK"),
    ("clinic:monthly_export_pdf", "clinic.monthly_pdf", "application/pdf", b"%PDF"),
]


@pytest.mark.parametrize("url_name,kind,content_type,magic", MONTHLY_ROUTES)
def test_nurse_downloads_the_monthly_file_and_the_export_is_audited(
    client_as, nurse_user, school, student_user, monkeypatch, url_name, kind, content_type, magic
):
    # التصديرُ يمرّ على الوظيفة الخلفيّة كسائر التصديرات: الطلبُ يُنشئ الصفَّ ويكتب سطرَ التدقيق،
    # ثمّ يُشغَّل العاملُ يدويّاً فيُبنى الملفُّ بالباني المسجَّل نفسه ويُنزَّل.
    monkeypatch.setattr("core.tasks.run_export_job.apply_async", lambda *a, **k: None)
    _visit(school, student_user, nurse_user, _in_month(), service_code="bandage")
    client = client_as(nurse_user)
    before = AuditLog.objects.filter(action="export", object_repr__startswith=kind).count()

    resp = client.get(
        reverse(url_name) + "?year=2026&month=9", HTTP_X_REQUESTED_WITH="XMLHttpRequest"
    )

    assert resp.status_code == 202
    job = ExportJob.objects.get(kind=kind)
    assert "month=9" in job.query_string and "year=2026" in job.query_string
    assert (
        AuditLog.objects.filter(action="export", object_repr__startswith=kind).count() == before + 1
    )
    run_job(str(job.id))
    job.refresh_from_db()
    assert job.status == "done" and job.content_type == content_type

    download = client.get(reverse("export_download", args=[job.id]))
    assert download.status_code == 200
    assert download["Content-Type"] == content_type
    assert download.content.startswith(magic)
    # لا اسمَ طالبٍ في سطر التدقيق ولا في اسم الملف (PDPPL)
    audit = AuditLog.objects.filter(action="export", object_repr__startswith=kind).latest(
        "timestamp"
    )
    assert student_user.full_name not in f"{audit.object_repr} {audit.changes}"


@pytest.mark.parametrize("who", ["teacher_user", "psychologist_user"])
@pytest.mark.parametrize("url_name", [route[0] for route in MONTHLY_ROUTES])
def test_users_without_clinic_export_get_403_on_the_monthly_files(
    client_as, request, who, url_name
):
    user = request.getfixturevalue(who)
    assert not has_capability(user, "clinic.export")
    resp = client_as(user).get(reverse(url_name) + "?year=2026&month=9")
    assert resp.status_code == 403
    assert not ExportJob.objects.filter(requested_by=user).exists()


def test_statistics_shows_the_monthly_buttons_only_to_the_export_holder(
    client_as, nurse_user, teacher_user, psychologist_user
):
    xlsx = reverse("clinic:monthly_export_xlsx")
    pdf = reverse("clinic:monthly_export_pdf")
    page = client_as(nurse_user).get(reverse("clinic:statistics") + "?period=2026-09")
    assert page.status_code == 200
    body = page.content.decode()
    assert f"{xlsx}?year=2026&amp;month=9" in body
    assert f"{pdf}?year=2026&amp;month=9" in body

    for user in (teacher_user, psychologist_user):
        body = client_as(user).get(reverse("clinic:statistics")).content.decode()
        assert xlsx not in body and pdf not in body


def test_a_broken_period_falls_back_to_the_previous_month_without_an_error(client_as, nurse_user):
    page = client_as(nurse_user).get(reverse("clinic:statistics") + "?period=2026-13-x")
    assert page.status_code == 200
