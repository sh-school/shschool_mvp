"""
tests/test_clinic_counts_nav_link.py — رابطُ «اللوحة العدديّة» في لوحة العيادة وقائمة الخدمات (W-20261130-007 / CLN-08)

الرابطُ يظهر لحامل القدرة ``clinic.counts`` (بشرط ``can_open``) في ترويسة لوحة العيادة
وفي بند «العيادة المدرسية» من قائمة الخدمات، ولا يظهر لمن لا يحملها.
"""

import pytest
from django.urls import reverse

from core.capabilities import has_capability

# الشاشةُ تعدّ «اليوم»: بلا تثبيتٍ تتغيّر النتيجةُ بين منتصف ليل الدوحة وUTC.
pytestmark = pytest.mark.pin_clock


def _counts_href() -> str:
    return f'href="{reverse("clinic:counts")}"'


@pytest.mark.django_db
def test_nurse_sees_counts_link_in_clinic_dashboard_header(client_as, nurse_user):
    assert has_capability(nurse_user, "clinic.counts")
    body = client_as(nurse_user).get(reverse("clinic:dashboard")).content.decode()
    assert _counts_href() in body
    assert "اللوحة العددية" in body


@pytest.mark.django_db
def test_coordinator_sees_counts_link_in_services_menu(client_as, student_affairs_coordinator_user):
    # المنسّقُ يحمل clinic.counts بلا دورٍ جديد؛ البندُ يظهر في قائمة الخدمات حتّى لو غابت لوحةُ العيادة.
    # المنسّقُ الذي يتابع الطلاب يُحوَّل من «الرئيسيّة» إلى لوحة شؤون الطلاب (core/views_dashboard._role_home)،
    # فنتبعُ التحويلة لنقرأ الصفحةَ التي تعرض القائمة فعلًا.
    assert has_capability(student_affairs_coordinator_user, "clinic.counts")
    body = (
        client_as(student_affairs_coordinator_user)
        .get(reverse("dashboard"), follow=True)
        .content.decode()
    )
    assert _counts_href() in body
    assert "اللوحة العددية" in body


@pytest.mark.django_db
def test_teacher_without_counts_capability_sees_no_counts_link(client_as, teacher_user):
    assert not has_capability(teacher_user, "clinic.counts")
    body = client_as(teacher_user).get(reverse("dashboard")).content.decode()
    assert _counts_href() not in body
    assert "اللوحة العددية" not in body
