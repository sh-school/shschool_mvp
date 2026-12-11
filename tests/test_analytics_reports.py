"""
tests/test_analytics_reports.py
اختبارات التحليلات والتقارير

يغطي:
  - Analytics: APIs ترجع JSON صحيح
  - Reports: PDF/Excel generation لا يرمي أخطاء
  - التحقق من الصلاحيات — فقط الإدارة
"""

import json

import pytest

from assessments.models import SubjectClassSetup
from operations.models import Subject
from tests.conftest import ClassGroupFactory


@pytest.fixture
def subject(db, school):
    return Subject.objects.create(school=school, name_ar="الرياضيات", code="MATH")


@pytest.fixture
def setup_with_data(db, school, subject, class_group, teacher_user):
    return SubjectClassSetup.objects.create(
        school=school,
        subject=subject,
        class_group=class_group,
        teacher=teacher_user,
        academic_year="2025-2026",
    )


# ══════════════════════════════════════════════════
#  Analytics Views
# ══════════════════════════════════════════════════


class TestAnalyticsViews:
    def test_dashboard_as_principal(self, client_as, principal_user):
        c = client_as(principal_user)
        resp = c.get("/analytics/")
        assert resp.status_code == 200

    def test_dashboard_forbidden_for_teacher(self, client_as, teacher_user):
        c = client_as(teacher_user)
        resp = c.get("/analytics/")
        assert resp.status_code == 403

    def test_platform_developer_reaches_analytics_without_superuser(
        self, client_as, school, django_user_model
    ):
        """D-118م (يُلغي D-98م): لا حظرَ على platform_developer في أيّ صفحة."""
        from core.models.access import Membership, Role

        user = django_user_model.objects.create(
            must_change_password=False, national_id="28700000099", full_name="مطوّر"
        )
        user.set_password("Aa!23456789")
        user.save()
        role, _ = Role.objects.get_or_create(school=school, name="platform_developer")
        Membership.objects.create(user=user, school=school, role=role)

        resp = client_as(user).get("/analytics/")

        assert resp.status_code == 200

    def test_platform_developer_reaches_analytics_apis_as_superuser_too(
        self, client_as, school, django_user_model
    ):
        """الوصولُ بالدور نفسِه لا بتجاوز `is_superuser` وحدَه — ويبقى مع الصفتين."""
        from core.models.access import Membership, Role

        user = django_user_model.objects.create(
            must_change_password=False,
            national_id="28700000098",
            full_name="مطوّر-سوبريوزر",
            is_superuser=True,
        )
        user.set_password("Aa!23456789")
        user.save()
        role, _ = Role.objects.get_or_create(school=school, name="platform_developer")
        Membership.objects.create(user=user, school=school, role=role)

        resp = client_as(user).get("/analytics/api/attendance-trend/")

        assert resp.status_code == 200

    def test_api_attendance_trend(self, client_as, principal_user):
        c = client_as(principal_user)
        resp = c.get("/analytics/api/attendance-trend/")
        assert resp.status_code == 200
        data = json.loads(resp.content)
        assert isinstance(data, (dict, list))

    def test_api_grades_distribution(self, client_as, principal_user):
        c = client_as(principal_user)
        resp = c.get("/analytics/api/grades-distribution/")
        assert resp.status_code == 200

    def test_api_class_comparison(self, client_as, principal_user):
        c = client_as(principal_user)
        resp = c.get("/analytics/api/class-comparison/")
        assert resp.status_code == 200

    def test_api_subject_comparison(self, client_as, principal_user):
        c = client_as(principal_user)
        resp = c.get("/analytics/api/subject-comparison/")
        assert resp.status_code == 200

    def test_api_plan_progress(self, client_as, principal_user):
        c = client_as(principal_user)
        resp = c.get("/analytics/api/plan-progress/")
        assert resp.status_code == 200

    def test_api_failing_by_class(self, client_as, principal_user):
        c = client_as(principal_user)
        resp = c.get("/analytics/api/failing-by-class/")
        assert resp.status_code == 200

    def test_api_behavior_trend(self, client_as, principal_user):
        c = client_as(principal_user)
        resp = c.get("/analytics/api/behavior-trend/")
        assert resp.status_code == 200

    def test_api_clinic_stats(self, client_as, principal_user):
        c = client_as(principal_user)
        resp = c.get("/analytics/api/clinic-stats/")
        assert resp.status_code == 200

    def test_all_apis_return_json(self, client_as, principal_user):
        """كل APIs التحليلات ترجع JSON صالح"""
        c = client_as(principal_user)
        endpoints = [
            "/analytics/api/attendance-trend/",
            "/analytics/api/grades-distribution/",
            "/analytics/api/class-comparison/",
            "/analytics/api/subject-comparison/",
            "/analytics/api/plan-progress/",
            "/analytics/api/failing-by-class/",
            "/analytics/api/behavior-trend/",
            "/analytics/api/clinic-stats/",
        ]
        for url in endpoints:
            resp = c.get(url)
            assert resp.status_code == 200, f"Failed: {url}"
            assert resp["Content-Type"] == "application/json", f"Not JSON: {url}"


# ══════════════════════════════════════════════════
#  Reports Views
# ══════════════════════════════════════════════════


class TestReportsViews:
    def test_reports_index(self, client_as, principal_user):
        c = client_as(principal_user)
        resp = c.get("/reports/")
        assert resp.status_code == 200

    def test_reports_forbidden_for_student(self, client_as, student_user):
        c = client_as(student_user)
        resp = c.get("/reports/")
        assert resp.status_code == 403

    def test_class_results_pdf(self, client_as, principal_user, class_group):
        """فصلٌ بلا طلاب يعود إلى صفحة التقارير برسالة.

        كان يُعيد قالب الطباعة نفسه برسالة داخله — وهو يمتدّ من
        `base_qatar_report`: صفحةٌ بلا قائمة ولا فتات خبز ولا رجوع. والاختبار
        كان يوثّق ذلك بتعليق «200 = HTML fallback عند عدم وجود طلاب».
        """
        c = client_as(principal_user)
        resp = c.get(f"/reports/class/{class_group.id}/results/")
        assert resp.status_code == 302
        assert resp.url == "/reports/"

    def test_attendance_report(self, client_as, principal_user, class_group):
        c = client_as(principal_user)
        resp = c.get(f"/reports/class/{class_group.id}/attendance/")
        assert resp.status_code == 200

    def test_student_result_pdf(self, client_as, teacher_user, student_user):
        # معلّمٌ لا يدرّس الطالب: 403 (كان 200 — فجوةٌ قنّنها هذا الاختبار، W-20261101-007)
        c = client_as(teacher_user)
        resp = c.get(f"/reports/student/{student_user.id}/result/")
        assert resp.status_code == 403

    def test_class_results_excel(self, client_as, principal_user, class_group):
        c = client_as(principal_user)
        resp = c.get(f"/reports/class/{class_group.id}/results/excel/")
        # خلفيٌّ عبر سجلّ التصدير (W-20261027-029): يُحوَّل إلى صفحة المهمّة لا ملفٍّ مباشر
        assert resp.status_code == 302 and resp["Location"].startswith("/exports/")

    def test_attendance_excel(self, client_as, principal_user, class_group):
        c = client_as(principal_user)
        resp = c.get(f"/reports/class/{class_group.id}/attendance/excel/")
        # خلفيٌّ عبر سجلّ التصدير (W-20261021-011): صفحةُ المهمّة لا ملفٌّ مباشر
        assert resp.status_code == 302 and resp["Location"].startswith("/exports/")

    def test_behavior_excel(self, client_as, principal_user):
        c = client_as(principal_user)
        resp = c.get("/reports/behavior/excel/")
        assert resp.status_code == 302 and resp["Location"].startswith("/exports/")


# ══════════════════════════════════════════════════
#  قائمة العام في لوحة التحليلات: الجاري وسنواتُ الشعب، و?year= من الخيارات وحدها
# ══════════════════════════════════════════════════


def _option(html: str, year: str) -> str:
    """وسمُ الخيار بقيمة العام — أو سلسلةٌ فارغة إن غاب."""
    import re

    match = re.search(rf'<option value="{re.escape(year)}"[^>]*>', html)
    return match.group(0) if match else ""


class TestAnalyticsYearChoices:
    def test_the_current_year_is_offered_and_selected_without_a_query(
        self, client_as, principal_user, seeded_calendar
    ):
        html = client_as(principal_user).get("/analytics/").content.decode("utf-8")
        assert "selected" in _option(html, seeded_calendar), seeded_calendar

    def test_an_old_class_year_is_offered_and_selected_when_asked(
        self, client_as, principal_user, school, seeded_calendar
    ):
        ClassGroupFactory(school=school, academic_year="2023-2024")
        html = client_as(principal_user).get("/analytics/").content.decode("utf-8")
        assert _option(html, "2023-2024"), "سنةُ شعبةٍ قديمةٍ تظهر خيارًا"
        assert "selected" not in _option(html, "2023-2024")

        html = (
            client_as(principal_user)
            .get("/analytics/", {"year": "2023-2024"})
            .content.decode("utf-8")
        )
        assert "selected" in _option(html, "2023-2024")
        assert "selected" not in _option(html, seeded_calendar)

    def test_an_unknown_year_falls_back_to_the_current_one(
        self, client_as, principal_user, seeded_calendar
    ):
        html = (
            client_as(principal_user)
            .get("/analytics/", {"year": "1999-2000"})
            .content.decode("utf-8")
        )
        assert "selected" in _option(html, seeded_calendar)
        assert "1999-2000" not in html, "القيمةُ غيرُ الموجودة لا تُعرض ولا تُقبل"
