"""[W-20261130-001] بذرُ المعاينة: موادٌ وإسنادٌ وقسمُ منسّق وصلاحيةُ التقرير الشهري للمدير — متساوي الأثر وعلى المعاينة وحدَها."""

import pytest
from django.core.management import CommandError, call_command

from core import capability_grants, preview_school_seed
from core.models import CustomUser, Department, School
from operations.models import Subject, SubjectClassAssignment
from parents import monthly_selectors

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

COMMAND_MODULE = "operations.management.commands.seed_preview_teaching"
PASSWORD = "pv-test-password-x"  # pragma: allowlist secret — كلمةٌ اصطناعيّة للاختبار وحده


@pytest.fixture
def preview(monkeypatch):
    """بيئةُ معاينةٍ مُحاكاة: البذرُ الكاملُ يمرّ عبر الأمر، والأمرُ يتحقّق من البيئة."""
    monkeypatch.setattr(f"{COMMAND_MODULE}.in_preview_environment", lambda: True)


def _person(school: School, national_id: str) -> CustomUser:
    return CustomUser.objects.get(national_id=national_id)


def _seeded_school(preview) -> School:
    preview_school_seed.seed(PASSWORD)
    return School.objects.get(code=preview_school_seed.SCHOOL_CODE)


def test_teacher_gets_nonempty_loads_after_seed(preview):
    school = _seeded_school(preview)
    teacher = _person(school, preview_school_seed.ROLES["teacher"])
    ese = _person(school, preview_school_seed.ROLES["ese_teacher"])

    for user in (teacher, ese):
        classes = set(
            SubjectClassAssignment.objects.filter(
                school=school, teacher=user, is_active=True
            ).values_list("class_group_id", flat=True)
        )
        assert len(classes) >= 2
        for klass in classes:
            subjects = SubjectClassAssignment.objects.filter(
                school=school, teacher=user, class_group_id=klass, is_active=True
            )
            assert subjects.count() >= 2

    loads = monthly_selectors.teacher_loads(school, teacher_ids=[teacher.pk])
    assert loads
    assert all(load.teacher.pk == teacher.pk for load in loads)
    assert all(load.enrollments for load in loads)


def test_coordinator_department_holds_coordinator_and_two_teachers(preview):
    school = _seeded_school(preview)
    coordinator = _person(school, preview_school_seed.ROLES["coordinator"])
    teacher = _person(school, preview_school_seed.ROLES["teacher"])
    ese = _person(school, preview_school_seed.ROLES["ese_teacher"])

    department = Department.objects.get(school=school, head=coordinator)
    assert {teacher.pk, ese.pk} <= department.get_teacher_ids()


def test_principal_holds_monthly_report_officer_grant(preview):
    school = _seeded_school(preview)
    principal = _person(school, preview_school_seed.ROLES["principal"])

    assert capability_grants.holds(principal, monthly_selectors.CAPABILITY)


def test_seeding_twice_adds_nothing(preview):
    school = _seeded_school(preview)
    before = (
        SubjectClassAssignment.objects.filter(school=school).count(),
        Subject.objects.filter(school=school).count(),
        Department.objects.filter(school=school).count(),
    )
    preview_school_seed.seed(PASSWORD)
    after = (
        SubjectClassAssignment.objects.filter(school=school).count(),
        Subject.objects.filter(school=school).count(),
        Department.objects.filter(school=school).count(),
    )
    assert before == after
    assert before[0] > 0


def test_subject_names_carry_preview_prefix(preview):
    school = _seeded_school(preview)
    names = list(Subject.objects.filter(school=school).values_list("name_ar", flat=True))
    assert len(names) == 3
    assert all(name.startswith("[وهميّ] ") for name in names)


def test_command_refuses_outside_preview(monkeypatch):
    school = School.objects.create(code="PVX", name="[وهميّ] مدرسة اختبار")
    monkeypatch.setattr(f"{COMMAND_MODULE}.in_preview_environment", lambda: False)
    with pytest.raises(CommandError):
        call_command("seed_preview_teaching", school=school.code)
    assert not SubjectClassAssignment.objects.filter(school=school).exists()
