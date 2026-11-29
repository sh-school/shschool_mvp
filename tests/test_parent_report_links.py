"""[W-20261129-001] روابطُ تقارير أولياء الأمور: الرفعُ والرابطُ العامّ والقفلُ وملفُّ Excel."""

import io
import logging
import zipfile
from datetime import date, timedelta

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from core.models import AuditLog, ParentStudentLink, StudentEnrollment
from parents.models import ParentReportBatch, ParentReportLink

from .conftest import ClassGroupFactory, MembershipFactory, RoleFactory, UserFactory

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

PDF = b"%PDF-1.4 " + "تقرير".encode()
NID = "29000000001"
NID_NO_PHONE = "29000000002"
UNKNOWN_NID = "29000000009"
PARENT_PHONE = "+97455000001"


@pytest.fixture(autouse=True)
def _isolated(settings, tmp_path):
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": str(tmp_path)},
        },
    }
    cache.clear()


def _member(school, role, **extra):
    user = UserFactory(**extra)
    MembershipFactory(user=user, school=school, role=RoleFactory(school=school, name=role))
    return user


def _student(school, group, nid, name):
    student = _member(school, "student", national_id=nid, full_name=name)
    StudentEnrollment.objects.create(student=student, class_group=group)
    return student


@pytest.fixture
def developer(school):
    return _member(school, "platform_developer", national_id="29000000007")


@pytest.fixture
def students(school):
    group = ClassGroupFactory(school=school, grade="G7", section="1")
    with_phone = _student(school, group, NID, "سالم الاختباريّ")
    without_phone = _student(school, group, NID_NO_PHONE, "ناصر الاختباريّ")
    parent = _member(school, "parent", national_id="29000000005", phone=PARENT_PHONE)
    ParentStudentLink.objects.create(school=school, parent=parent, student=with_phone)
    return with_phone, without_phone


def _zip(names, content=PDF):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, content)
    buffer.seek(0)
    buffer.name = "reports.zip"
    return buffer


def _upload(client, developer, names=None, content=PDF, title="تقرير نوفمبر"):
    client.force_login(developer)
    names = names or [f"{NID}.pdf", f"{NID_NO_PHONE}.pdf", f"{UNKNOWN_NID}.pdf"]
    return client.post(
        reverse("parent_report_batches"), {"title": title, "archive": _zip(names, content)}
    )


@pytest.fixture
def link(client, developer, students):
    _upload(client, developer)
    client.logout()
    return ParentReportLink.objects.get(student=students[0])


def _open(client, token):
    return client.get(reverse("parent_report_open", args=[token]))


def _assert_nothing_shown(response):
    assert response["Content-Type"].startswith("text/html")
    body = response.content.decode()
    assert "%PDF" not in body
    assert 'name="digits"' not in body
    assert "الاختباريّ" not in body


def test_upload_matches_counts_and_does_not_duplicate(client, developer, students):
    response = _upload(client, developer)

    summary = response.context["summary"]
    assert (summary.matched, summary.unmatched, summary.without_phone) == (2, 1, 1)
    before = dict(ParentReportLink.objects.values_list("student_id", "token"))

    again = _upload(client, developer, content=PDF + b" v2").context["summary"]

    assert (again.matched, again.created) == (2, 0)
    assert ParentReportBatch.objects.count() == 1
    assert dict(ParentReportLink.objects.values_list("student_id", "token")) == before
    for link in ParentReportLink.objects.all():
        assert NID not in link.token and NID not in link.file.name
        assert link.file.name.startswith("parent_reports/")


def test_invalid_zip_creates_nothing(client, developer, students):
    client.force_login(developer)
    bad = io.BytesIO(b"not a zip")
    bad.name = "reports.zip"

    response = client.post(reverse("parent_report_batches"), {"title": "د", "archive": bad})

    assert response.status_code == 200
    assert not ParentReportBatch.objects.exists()


def test_valid_token_streams_pdf_directly_and_records_time(client, link):
    response = _open(client, link.token)

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"].startswith("inline")
    assert response.content == PDF
    assert "no-store" in response["Cache-Control"]
    assert "noindex" in response["X-Robots-Tag"]
    assert "Location" not in response
    link.refresh_from_db()
    assert link.open_count == 1 and link.first_opened_at and link.last_opened_at
    entry = AuditLog.objects.get(action="export", object_id=str(link.pk))
    assert entry.changes["kind"] == "parents.report_link_open" and entry.user is None


def test_every_open_is_counted(client, link):
    _open(client, link.token)
    first = ParentReportLink.objects.get(pk=link.pk).first_opened_at

    _open(client, link.token)

    link.refresh_from_db()
    assert link.open_count == 2
    assert link.first_opened_at == first and link.last_opened_at >= first


def test_wrong_token_shows_nothing(client, link):
    for response in (_open(client, "x" * 32), _open(client, "x" * 32)):
        assert response.status_code == 404
        _assert_nothing_shown(response)


def test_post_is_refused_and_opens_nothing(client, link):
    response = client.post(reverse("parent_report_open", args=[link.token]), {"digits": "0000"})

    assert response.status_code == 405
    _assert_nothing_shown(response)


@pytest.mark.parametrize("case", ["expired", "link_revoked", "batch_revoked"])
def test_expired_or_revoked_link_shows_nothing(client, developer, link, case):
    if case == "expired":
        ParentReportLink.objects.filter(pk=link.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
    else:
        client.force_login(developer)
        if case == "link_revoked":
            client.post(reverse("parent_report_link_revoke", args=[link.pk]))
        else:
            client.post(reverse("parent_report_batch_revoke", args=[link.batch_id]))
        client.logout()

    response = _open(client, link.token)

    assert response.status_code == 404
    _assert_nothing_shown(response)


def test_link_lives_thirty_days(link):
    assert timedelta(days=29, hours=23) < link.expires_at - timezone.now() <= timedelta(days=30)


def test_rate_limit_blocks_flooding(client, link, settings):
    settings.RATELIMIT_ENABLE = True
    # أكثرُ من ضعف الحدّ: النافذةُ ثابتةٌ وقد تنقلب أثناء الحلقة.
    statuses = [_open(client, "y" * 32).status_code for _ in range(70)]

    assert 403 in statuses


@pytest.mark.parametrize("role", ["principal", "teacher", "parent"])
def test_non_developer_gets_403_on_upload_and_export(client, school, link, role):
    # بموافقةٍ مسجَّلة كي لا يحوّل وسيطُ موافقة وليّ الأمر الطلبَ قبل حارس الصفحة.
    client.force_login(
        _member(school, role, national_id="29000000008", consent_given_at=timezone.now())
    )
    batch = link.batch_id

    assert client.get(reverse("parent_report_batches")).status_code == 403
    assert (
        client.post(
            reverse("parent_report_batches"), {"title": "د", "archive": _zip([f"{NID}.pdf"])}
        ).status_code
        == 403
    )
    assert client.post(reverse("parent_report_batch_xlsx", args=[batch])).status_code == 403
    assert client.post(reverse("parent_report_batch_revoke", args=[batch])).status_code == 403
    assert client.get(reverse("parent_report_batch", args=[batch])).status_code == 403


def test_excel_has_grade_sheets_arabic_rows_and_no_phone_sheet(client, developer, school, link):
    school.name = "مدرسة الشحانية الإعدادية الثانوية للبنين"
    school.save(update_fields=["name"])
    # دفعةٌ مرفوعةٌ قبل حفظ الشهر ملأتها الهجرةُ «نوفمبر 2026» (W-20261129-004).
    ParentReportBatch.objects.filter(pk=link.batch_id).update(report_month=date(2026, 11, 1))
    client.force_login(developer)

    response = client.post(reverse("parent_report_batch_xlsx", args=[link.batch_id]))

    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    workbook = load_workbook(io.BytesIO(response.content))
    assert workbook.sheetnames == [f"الصف {n}" for n in range(7, 13)] + ["بلا هاتف"]
    header, row = list(workbook["الصف 7"].iter_rows(values_only=True))
    assert header == ("اسم الطالب", "الشعبة", "هاتف ولي الأمر", "الرابط", "نص الرسالة")
    url = f"http://testserver/r/{link.token}/"
    assert row[:4] == ("سالم الاختباريّ", "7/1", PARENT_PHONE.removeprefix("+"), url)
    assert row[4] == (
        f"ولي أمر الطالب سالم الاختباريّ المحترم، تقرير أداء ابنكم لشهر نوفمبر 2026: {url}\n"
        "مدرسة الشحانية الإعدادية الثانوية للبنين"
    )
    missing = list(workbook["بلا هاتف"].iter_rows(values_only=True))[1:]
    assert [r[0] for r in missing] == ["ناصر الاختباريّ"]


def test_detail_page_lists_links(client, developer, link):
    client.force_login(developer)

    response = client.get(reverse("parent_report_batch", args=[link.batch_id]))

    assert "سالم الاختباريّ" in response.content.decode()


def test_neither_national_id_nor_phone_reaches_url_or_logs(client, developer, students, caplog):
    caplog.set_level(logging.DEBUG)
    _upload(client, developer)
    link = ParentReportLink.objects.get(student=students[0])
    client.post(reverse("parent_report_batch_xlsx", args=[link.batch_id]))
    client.logout()
    _open(client, link.token)

    url = reverse("parent_report_open", args=[link.token])
    app_logs = "\n".join(
        r.getMessage() for r in caplog.records if not r.name.startswith("django.db")
    )
    for secret in (NID, NID_NO_PHONE, PARENT_PHONE.removeprefix("+")):
        assert secret not in url
        assert secret not in app_logs


def test_erasure_removes_the_link_and_its_file(school, link):
    from governance.erasure_service import _lazy_file_field_models, _lazy_student_fk_models

    assert (ParentReportLink, "student", False) in _lazy_student_fk_models()
    assert (ParentReportLink, "student", "file") in _lazy_file_field_models()


def test_migrations_match_models():
    call_command("makemigrations", "parents", check=True, dry_run=True)
