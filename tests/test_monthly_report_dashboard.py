"""[W-20261129-006] لوحاتُ إنجاز التقرير الشهري وقاعدةُ التذكير."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from core import capability_grants
from core.models import Department, Membership, StudentEnrollment
from notifications.models import InAppNotification
from operations.models import Subject, SubjectClassAssignment
from parents import monthly_dashboard, monthly_selectors
from parents.models import MonthlyReportCycle, MonthlyReportEntry
from parents.templatetags.monthly_report import monthly_report_card

from .conftest import ClassGroupFactory, MembershipFactory, RoleFactory, UserFactory

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]


def _member(school, role, department=None, **extra):
    user = UserFactory(**extra)
    MembershipFactory(user=user, school=school, role=RoleFactory(school=school, name=role))
    if department is not None:
        Membership.objects.filter(user=user, school=school).update(department_obj=department)
    return user


def _assign(school, teacher, section):
    group = ClassGroupFactory(school=school, grade="G7", section=section)
    subject = Subject.objects.create(school=school, name_ar=f"مادة {section}")
    SubjectClassAssignment.objects.create(
        school=school,
        class_group=group,
        subject=subject,
        teacher=teacher,
        weekly_periods=3,
        academic_year=monthly_selectors.academic_year_for_school(school),
    )
    pupils = [_member(school, "student") for _ in range(2)]
    for pupil in pupils:
        StudentEnrollment.objects.create(student=pupil, class_group=group)
    return group, subject, pupils


def _grant(user, principal):
    capability_grants.grant(
        user=user,
        capability=monthly_selectors.CAPABILITY,
        by=principal,
        reason="تكليف التقرير الشهري",
    )


@pytest.fixture
def world(school):
    first = Department.objects.create(school=school, name="قسم ألف", code="a")
    second = Department.objects.create(school=school, name="قسم باء", code="b")
    principal = _member(school, "principal")
    officer = _member(school, "admin", full_name="مسؤول التقرير")
    _grant(officer, principal)
    head_a = _member(school, "coordinator", first, full_name="منسق ألف")
    head_b = _member(school, "coordinator", second, full_name="منسق باء")
    teacher_a = _member(school, "teacher", first, full_name="معلم ألف")
    teacher_b = _member(school, "teacher", second, full_name="معلم باء")
    load_a = _assign(school, teacher_a, "1")
    _assign(school, teacher_b, "2")
    cycle = MonthlyReportCycle.objects.create(
        school=school,
        month=timezone.localdate().replace(day=1),
        period_line="من 1 إلى 30",
        closes_at=timezone.now() + timedelta(days=3),
    )
    return {
        "school": school,
        "cycle": cycle,
        "principal": principal,
        "officer": officer,
        "head_a": head_a,
        "head_b": head_b,
        "teacher_a": teacher_a,
        "teacher_b": teacher_b,
        "dept_a": first,
        "dept_b": second,
        "load_a": load_a,
    }


def _entry(world, pupil, **values):
    group, subject, _pupils = world["load_a"]
    MonthlyReportEntry.objects.create(
        school=world["school"],
        cycle=world["cycle"],
        student=pupil,
        class_group=group,
        subject=subject,
        **values,
    )


def _page(client, world, user, query=""):
    client.force_login(world[user])
    return client.get(reverse("monthly_report_progress", args=[world["cycle"].pk]) + query)


def _remind(client, world, user, target=None):
    client.force_login(world[user])
    data = {"user": str(world[target].pk)} if target else {}
    return client.post(reverse("monthly_report_remind", args=[world["cycle"].pk]), data)


def _reminded():
    return set(InAppNotification.objects.values_list("user_id", flat=True))


def test_coordinator_sees_own_department_only(client, world):
    page = _page(client, world, "head_a")
    assert page.status_code == 200
    body = page.content.decode()
    assert "معلم ألف" in body
    assert "معلم باء" not in body
    assert "قسم باء" not in body
    other = f"?department={world['dept_b'].pk}"
    assert _page(client, world, "head_a", other).status_code == 403
    own = f"?department={world['dept_a'].pk}"
    assert _page(client, world, "head_a", own).status_code == 200


def test_officer_sees_every_department(client, world):
    body = _page(client, world, "officer").content.decode()
    for text in ("قسم ألف", "قسم باء", "معلم ألف", "معلم باء", "تذكير المنسق منسق ألف"):
        assert text in body


def test_coordinator_who_is_officer_sees_all(client, world):
    _grant(world["head_a"], world["principal"])
    body = _page(client, world, "head_a").content.decode()
    assert "معلم ألف" in body and "معلم باء" in body


def test_plain_teacher_gets_403(client, world):
    assert _page(client, world, "teacher_a").status_code == 403
    assert _remind(client, world, "teacher_a").status_code == 403
    assert _remind(client, world, "teacher_a", "teacher_b").status_code == 403
    assert not InAppNotification.objects.exists()


def test_officer_reminds_coordinators_only(client, world):
    assert _remind(client, world, "officer", "teacher_a").status_code == 403
    assert not InAppNotification.objects.exists()
    assert _remind(client, world, "officer", "head_a").status_code == 302
    assert _reminded() == {world["head_a"].pk}
    InAppNotification.objects.all().delete()
    assert _remind(client, world, "officer").status_code == 302
    assert _reminded() == {world["head_a"].pk, world["head_b"].pk}


def test_coordinator_reminds_own_department_only(client, world):
    for target in ("teacher_b", "head_b"):
        assert _remind(client, world, "head_a", target).status_code == 403
    assert not InAppNotification.objects.exists()
    assert _remind(client, world, "head_a").status_code == 302
    assert _reminded() == {world["teacher_a"].pk}


def test_officer_coordinator_reminds_heads_and_own_teachers(client, world):
    _grant(world["head_a"], world["principal"])
    assert _remind(client, world, "head_a", "teacher_b").status_code == 403
    assert _remind(client, world, "head_a").status_code == 302
    assert _reminded() == {world["head_b"].pk, world["teacher_a"].pk}


def test_percent_counts_academic_and_behavior_only(world):
    first, second = world["load_a"][2]
    row = monthly_dashboard.dashboard(world["cycle"], world["head_a"]).teachers[0]
    assert (row.status, row.percent, row.last_at) == ("idle", 0, None)

    _entry(world, first, academic="good", behavior="committed_active")
    # أكاديميٌّ وملاحظةٌ بلا سلوكيّ لا يُحتسبان.
    _entry(world, second, academic="good", notes=["absent"])
    board = monthly_dashboard.dashboard(world["cycle"], world["officer"])
    row = next(r for r in board.teachers if r.teacher.pk == world["teacher_a"].pk)
    assert (row.done, row.total, row.percent, row.status) == (1, 2, 50, "running")
    assert row.last_at is not None
    assert (board.done, board.total, board.percent) == (1, 4, 25)
    # الأقلُّ إنجازاً أوّلاً.
    assert [d.name for d in board.departments] == ["قسم باء", "قسم ألف"]

    MonthlyReportEntry.objects.filter(student=second).update(behavior="committed_active")
    board = monthly_dashboard.dashboard(world["cycle"], world["officer"])
    department = next(d for d in board.departments if d.name == "قسم ألف")
    assert (department.complete_count, department.incomplete_count) == (1, 0)
    assert department.coordinators == []


def test_closed_cycle_is_readable_without_reminders(client, world):
    MonthlyReportCycle.objects.filter(pk=world["cycle"].pk).update(closed_at=timezone.now())
    for user in ("officer", "head_a"):
        page = _page(client, world, user)
        assert page.status_code == 200
        assert "تذكير من لم يكمل" not in page.content.decode()
        request = SimpleNamespace(school=world["school"], user=world[user])
        assert monthly_report_card({"request": request})["board"] == world["cycle"]
    assert _remind(client, world, "head_a").status_code == 302
    assert not InAppNotification.objects.exists()


def test_queries_do_not_grow_per_teacher(world):
    def count():
        with CaptureQueriesContext(connection) as queries:
            board = monthly_dashboard.dashboard(world["cycle"], world["officer"])
            for row in board.teachers:
                [(str(load.class_group), load.subject.name_ar) for load in row.loads]
        return len(queries)

    count()
    before = count()
    for number in range(3, 7):
        _assign(world["school"], _member(world["school"], "teacher", world["dept_a"]), str(number))
    assert count() == before
