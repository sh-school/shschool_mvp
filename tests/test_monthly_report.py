"""[W-20261129-003] التقرير الشهري (1/2): الصلاحيةُ والدورةُ وإدخالُ المعلّمين."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from core import capability_grants
from core.models import StudentEnrollment
from notifications.models import InAppNotification
from operations.models import Subject, SubjectClassAssignment
from parents import monthly_selectors, monthly_services
from parents.models import MonthlyReportCycle, MonthlyReportEntry

from .conftest import ClassGroupFactory, MembershipFactory, RoleFactory, UserFactory

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]


def _member(school, role, **extra):
    user = UserFactory(**extra)
    MembershipFactory(user=user, school=school, role=RoleFactory(school=school, name=role))
    return user


def _assign(school, teacher, section, subject_name):
    group = ClassGroupFactory(school=school, grade="G7", section=section)
    subject = Subject.objects.create(school=school, name_ar=subject_name)
    SubjectClassAssignment.objects.create(
        school=school,
        class_group=group,
        subject=subject,
        teacher=teacher,
        weekly_periods=3,
        academic_year=monthly_selectors.academic_year_for_school(school),
    )
    student = _member(school, "student", full_name=f"طالب {section}")
    StudentEnrollment.objects.create(student=student, class_group=group)
    return group, subject, student


@pytest.fixture
def world(school):
    teacher = _member(school, "teacher", full_name="معلم أول")
    other = _member(school, "teacher", full_name="معلم ثان")
    officer = _member(school, "teacher", full_name="مسؤول التقرير")
    principal = _member(school, "principal")
    capability_grants.grant(
        user=officer,
        capability=monthly_selectors.CAPABILITY,
        by=principal,
        reason="تكليف التقرير الشهري",
    )
    group, subject, student = _assign(school, teacher, "1", "مادة-ألف")
    other_group, other_subject, other_student = _assign(school, other, "2", "مادة-باء")
    return {
        "school": school,
        "teacher": teacher,
        "other": other,
        "officer": officer,
        "principal": principal,
        "args": [group.pk, subject.pk],
        "student": student,
        "other_args": [other_group.pk, other_subject.pk],
        "other_student": other_student,
    }


def _cycle(world):
    return MonthlyReportCycle.objects.create(
        school=world["school"],
        month=timezone.localdate().replace(day=1),
        period_line="من 1 إلى 30",
        closes_at=timezone.now() + timedelta(days=3),
    )


def _save(client, args, student, **data):
    payload = {"student": str(student.pk), "academic": "good", "behavior": "committed_active"}
    payload.update(data)
    return client.post(reverse("monthly_report_save", args=args), payload)


def _open_data():
    closes = timezone.localtime() + timedelta(days=2)
    return {
        "month": f"{closes:%Y-%m}",
        "period_line": "فترة الرصد",
        "closes_at": f"{closes:%Y-%m-%dT%H:%M}",
    }


def test_only_officer_opens_cycle(client, world):
    url = reverse("monthly_report_manage")
    for key in ("teacher", "principal"):
        client.force_login(world[key])
        assert client.post(url, _open_data()).status_code == 403
    assert not MonthlyReportCycle.objects.exists()

    client.force_login(world["officer"])
    assert client.get(url).status_code == 200
    assert client.post(url, _open_data()).status_code == 302
    cycle = MonthlyReportCycle.objects.get()
    assert cycle.is_open
    assert client.get(url).status_code == 200


def test_settings_grants_and_revokes_officer(client, world):
    url = reverse("monthly_report_settings")
    client.force_login(world["teacher"])
    assert client.get(url).status_code == 403

    client.force_login(world["principal"])
    assert client.get(url).status_code == 200
    data = {"user": str(world["other"].pk), "reason": "تكليف جديد"}
    assert client.post(url, data).status_code == 302
    assert monthly_selectors.is_officer(world["other"], world["school"])
    assert client.post(url, {**data, "revoke": "1"}).status_code == 302
    assert not monthly_selectors.is_officer(world["other"], world["school"])


def test_settings_link_in_menu_not_on_dashboard_card(client, world):
    url = reverse("monthly_report_settings")
    client.force_login(world["principal"])
    page = client.get(reverse("dashboard")).content.decode()
    assert page.count(f'href="{url}"') == 1
    assert "إدارة دورات التقرير" not in page

    client.force_login(world["teacher"])
    assert url not in client.get(reverse("dashboard")).content.decode()


def test_teacher_sees_and_edits_only_own_classes(client, world):
    cycle = _cycle(world)
    client.force_login(world["teacher"])
    page = client.get(reverse("monthly_report_mine"))
    assert "مادة-ألف" in page.content.decode()
    assert "مادة-باء" not in page.content.decode()
    assert client.get(reverse("monthly_report_sheet", args=world["args"])).status_code == 200

    other = world["other_args"]
    assert client.get(reverse("monthly_report_sheet", args=other)).status_code == 404
    assert _save(client, other, world["other_student"]).status_code == 404
    fill = client.post(reverse("monthly_report_fill", args=other), {"academic": "good"})
    assert fill.status_code == 404
    # طالبٌ من شعبةٍ أخرى عبر شعبته هو مرفوض.
    assert _save(client, world["args"], world["other_student"]).status_code == 400
    assert not MonthlyReportEntry.objects.filter(cycle=cycle).exists()

    assert _save(client, world["args"], world["student"], notes=["sleeping", "absent"]).json()["ok"]
    entry = MonthlyReportEntry.objects.get()
    assert entry.notes == ["sleeping", "absent"]
    assert (
        monthly_selectors.teacher_loads(world["school"], [world["teacher"].pk], cycle)[0].percent
        == 100
    )


def test_no_entry_outside_open_cycle(client, world):
    client.force_login(world["teacher"])
    assert _save(client, world["args"], world["student"]).status_code == 403

    cycle = _cycle(world)
    monthly_services.close_cycle(cycle)
    assert _save(client, world["args"], world["student"]).status_code == 403
    load = monthly_selectors.teacher_loads(world["school"], [world["teacher"].pk])[0]
    with pytest.raises(monthly_services.MonthlyReportError):
        monthly_services.save_row(
            cycle, load, str(world["student"].pk), "good", "", [], world["teacher"]
        )
    assert not MonthlyReportEntry.objects.exists()

    client.force_login(world["officer"])
    reopen = reverse("monthly_report_reopen", args=[cycle.pk])
    client.post(reopen, {"closes_at": _open_data()["closes_at"]})
    client.force_login(world["teacher"])
    assert _save(client, world["args"], world["student"]).status_code == 200


def test_deadline_closes_cycle(client, world):
    cycle = _cycle(world)
    MonthlyReportCycle.objects.filter(pk=cycle.pk).update(
        closes_at=timezone.now() - timedelta(minutes=1)
    )
    client.force_login(world["teacher"])
    assert _save(client, world["args"], world["student"]).status_code == 403


def test_fill_all_keeps_entered_values_without_confirmation(client, world):
    _cycle(world)
    client.force_login(world["teacher"])
    _save(client, world["args"], world["student"], academic="weak", behavior="")
    url = reverse("monthly_report_fill", args=world["args"])
    data = {"academic": "excellent", "behavior": "committed_passive"}

    client.post(url, data)
    entry = MonthlyReportEntry.objects.get()
    assert (entry.academic, entry.behavior) == ("weak", "committed_passive")

    client.post(url, {**data, "overwrite": "1"})
    entry.refresh_from_db()
    assert entry.academic == "excellent"


def test_coordinator_is_read_only(client, world, monkeypatch):
    cycle = _cycle(world)
    coordinator = _member(world["school"], "coordinator")
    monkeypatch.setattr(
        monthly_selectors, "get_department_teacher_ids", lambda user: {world["teacher"].pk}
    )
    client.force_login(coordinator)
    page = client.get(reverse("monthly_report_progress", args=[cycle.pk]))
    assert page.status_code == 200
    assert "معلم أول" in page.content.decode()
    assert "معلم ثان" not in page.content.decode()
    assert _save(client, world["args"], world["student"]).status_code == 404
    for name in ("monthly_report_close", "monthly_report_remind"):
        assert client.post(reverse(name, args=[cycle.pk])).status_code == 403
    assert client.get(reverse("monthly_report_manage")).status_code == 403


def test_officer_reminds_incomplete_only(client, world):
    cycle = _cycle(world)
    client.force_login(world["teacher"])
    assert client.get(reverse("monthly_report_progress", args=[cycle.pk])).status_code == 403
    _save(client, world["args"], world["student"])

    client.force_login(world["officer"])
    assert client.get(reverse("monthly_report_progress", args=[cycle.pk])).status_code == 200
    client.post(reverse("monthly_report_remind", args=[cycle.pk]))
    reminded = set(InAppNotification.objects.values_list("user_id", flat=True))
    assert reminded == {world["other"].pk}


def test_dashboard_card_only_while_open(client, world):
    client.force_login(world["teacher"])
    assert "التقرير الشهري" not in client.get(reverse("dashboard")).content.decode()
    _cycle(world)
    page = client.get(reverse("dashboard")).content.decode()
    assert reverse("monthly_report_sheet", args=world["args"]) in page
    assert reverse("monthly_report_sheet", args=world["other_args"]) not in page
