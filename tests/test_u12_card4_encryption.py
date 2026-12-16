"""W-20261216-006 (U-12، البطاقة 4): تشفير أربعة حقولٍ حرّة.

AbsenceActionLog.note وGuardianContact.note وStudentAssessmentGrade.notes وLeaveRequest.reason.
بياناتُ الاختبار مصنَّعةٌ كلُّها (PDPPL)، ولا يُطبع نصٌّ؛ الأعدادُ وحدَها.
"""

import datetime as dt
import importlib
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace

import pytest
from django.apps import apps as django_apps
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection

from assessments.grading_batch import save_all_batched
from assessments.models import (
    GRADE_NOTE_MAX,
    Assessment,
    AssessmentPackage,
    StudentAssessmentGrade,
    SubjectClassSetup,
)
from assessments.services import GradeService
from core.encryption_sweep import FIELDS, count_plaintext, sweep
from core.fields import encrypted_field_names
from operations.guardian_contact import log_contact
from operations.models import (
    AbsenceActionLog,
    GuardianContact,
    Session,
    StudentAttendance,
    Subject,
)
from operations.services import absence_followup as followup
from staff_affairs.models import LeaveRequest
from tests.conftest import (
    MembershipFactory,
    RoleFactory,
    StudentEnrollmentFactory,
    UserFactory,
)

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

PREFIX = "gAAAAA"
TEXT = "ملاحظةٌ-مصنَّعة-للتشفير-فقط"
LONG = "ن" * 250

#: الحقولُ الأربعة: (النموذج، الحقل، الجدول).
_TABLES = {
    "action": (AbsenceActionLog, "note", "operations_absenceactionlog"),
    "contact": (GuardianContact, "note", "operations_guardiancontact"),
    "grade": (StudentAssessmentGrade, "notes", "assessments_studentassessmentgrade"),
    "leave": (LeaveRequest, "reason", "staff_affairs_leaverequest"),
}


def _raw(kind, pk):
    _model, col, table = _TABLES[kind]
    with connection.cursor() as cur:
        cur.execute(f"SELECT {col} FROM {table} WHERE id = %s", [pk])  # noqa: S608
        return cur.fetchone()[0]


def _set_raw(kind, pk, value):
    _model, col, table = _TABLES[kind]
    with connection.cursor() as cur:
        cur.execute(f"UPDATE {table} SET {col} = %s WHERE id = %s", [value, pk])  # noqa: S608


@pytest.fixture
def action(school, student_user, teacher_user):
    return AbsenceActionLog.objects.create(
        school=school,
        student=student_user,
        absence_date=dt.date(2026, 9, 6),
        status="done",
        note=TEXT,
        acted_by=teacher_user,
    )


@pytest.fixture
def absent_day(school, class_group, teacher_user, student_user):
    subject = Subject.objects.create(school=school, name_ar="الرياضيات", code="MATH")
    session = Session.objects.create(
        school=school,
        class_group=class_group,
        teacher=teacher_user,
        subject=subject,
        date=dt.date(2026, 9, 6),
        start_time=dt.time(8, 0),
        end_time=dt.time(8, 45),
        status="scheduled",
    )
    StudentAttendance.objects.create(
        session=session, student=student_user, school=school, status="absent"
    )
    return session.date


@pytest.fixture
def contact(school, student_user, teacher_user, absent_day):
    return log_contact(
        student=student_user,
        school=school,
        absence_date=absent_day,
        outcome="answered",
        by=teacher_user,
        note=TEXT,
    )


@pytest.fixture
def assessment(school, class_group, teacher_user):
    subject = Subject.objects.create(school=school, name_ar="العلوم", code="SCI")
    setup = SubjectClassSetup.objects.create(
        school=school,
        subject=subject,
        class_group=class_group,
        teacher=teacher_user,
        academic_year="2025-2026",
    )
    package = AssessmentPackage.objects.create(
        setup=setup,
        school=school,
        package_type="P1",
        semester="S1",
        weight=Decimal("50"),
        semester_max_grade=Decimal("40"),
    )
    return Assessment.objects.create(
        package=package,
        school=school,
        title="اختبار قصير",
        max_grade=Decimal("20"),
        weight_in_package=Decimal("100"),
        status="published",
    )


@pytest.fixture
def enrolled(school, class_group):
    role = RoleFactory(school=school, name="student")
    user = UserFactory(full_name="طالب مصنّع")
    MembershipFactory(user=user, school=school, role=role)
    StudentEnrollmentFactory(student=user, class_group=class_group)
    return user


@pytest.fixture
def grade(school, assessment, enrolled, teacher_user):
    return StudentAssessmentGrade.objects.create(
        assessment=assessment,
        student=enrolled,
        school=school,
        grade=Decimal("10"),
        notes=TEXT,
        entered_by=teacher_user,
    )


@pytest.fixture
def leave(school, teacher_user):
    return LeaveRequest.objects.create(
        school=school,
        staff=teacher_user,
        leave_type="sick",
        start_date=dt.date(2026, 6, 1),
        end_date=dt.date(2026, 6, 3),
        days_count=3,
        reason=TEXT,
    )


@pytest.fixture
def rows(action, contact, grade, leave):
    return {"action": action, "contact": contact, "grade": grade, "leave": leave}


@pytest.mark.parametrize("kind", ["action", "contact", "grade", "leave"])
def test_the_raw_value_is_ciphertext_and_the_orm_returns_the_text(rows, kind):
    model, col, _table = _TABLES[kind]
    pk = rows[kind].pk
    raw = _raw(kind, pk)
    assert raw.startswith(PREFIX)
    assert TEXT not in raw
    assert getattr(model.objects.get(pk=pk), col) == TEXT


@pytest.mark.parametrize("kind", ["action", "contact", "grade"])
def test_an_empty_value_stays_empty_raw(rows, kind):
    model, col, _table = _TABLES[kind]
    obj = rows[kind]
    # السجلُّ المضافُ إليه فقط يرفض الحفظَ بالمدير الافتراضيّ، فتُكتب القيمةُ الفارغةُ بمديرٍ أساس.
    model._base_manager.filter(pk=obj.pk).update(**{col: ""})
    assert _raw(kind, obj.pk) == ""
    assert count_plaintext(model, col) == 0


@pytest.mark.parametrize("kind", ["action", "contact", "grade", "leave"])
def test_each_field_is_rotated_with_the_key(kind):
    model, col, _table = _TABLES[kind]
    assert col in encrypted_field_names(model)


def test_the_four_fields_are_in_the_registry():
    registry = {(app, name, f) for app, name, fields in FIELDS for f in fields}
    assert ("operations", "AbsenceActionLog", "note") in registry
    assert ("operations", "GuardianContact", "note") in registry
    assert ("assessments", "StudentAssessmentGrade", "notes") in registry
    assert ("staff_affairs", "LeaveRequest", "reason") in registry


def test_sweep_encrypts_an_explicit_row_of_the_append_only_log(action):
    _set_raw("action", action.pk, TEXT)
    # المديرُ الافتراضيّ يرفض update، والكنسُ يمرّ بمديرٍ أساس بلا PermissionDenied.
    with pytest.raises(PermissionDenied):
        AbsenceActionLog.objects.filter(pk=action.pk).update(note="x")
    assert sweep(AbsenceActionLog, ("note",)) == {"note": 1}
    assert _raw("action", action.pk).startswith(PREFIX)
    assert AbsenceActionLog.objects.get(pk=action.pk).note == TEXT
    assert sweep(AbsenceActionLog, ("note",)) == {"note": 0}


def test_sweep_encrypts_the_other_three_fields(contact, grade, leave):
    for kind, obj in (("contact", contact), ("grade", grade), ("leave", leave)):
        model, col, _table = _TABLES[kind]
        _set_raw(kind, obj.pk, TEXT)
        assert sweep(model, (col,)) == {col: 1}
        assert _raw(kind, obj.pk).startswith(PREFIX)
        assert getattr(model.objects.get(pk=obj.pk), col) == TEXT


@pytest.mark.parametrize(
    ("kind", "module", "cut"),
    [
        ("action", "operations.migrations.0107_encrypt_followup_notes", 200),
        ("contact", "operations.migrations.0107_encrypt_followup_notes", 200),
        ("grade", "assessments.migrations.0021_encrypt_grade_notes", 200),
        ("leave", "staff_affairs.migrations.0010_encrypt_leave_reason", None),
    ],
)
def test_the_reverse_migration_decrypts_and_trims(rows, kind, module, cut):
    model, col, _table = _TABLES[kind]
    obj = rows[kind]
    model._base_manager.filter(pk=obj.pk).update(**{col: LONG})
    assert _raw(kind, obj.pk).startswith(PREFIX)

    editor = SimpleNamespace(connection=connection, quote_name=connection.ops.quote_name)
    importlib.import_module(module).decrypt_existing(django_apps, editor)

    raw = _raw(kind, obj.pk)
    assert not raw.startswith(PREFIX)
    assert raw == (LONG if cut is None else LONG[:cut])


def test_command_preview_apply_and_check(action):
    _set_raw("action", action.pk, TEXT)

    out = StringIO()
    call_command("encrypt_excuse_texts", stdout=out)
    assert "AbsenceActionLog.note: 1" in out.getvalue()
    assert TEXT not in out.getvalue()
    assert _raw("action", action.pk) == TEXT  # المعاينةُ لم تكتب

    with pytest.raises(CommandError):
        call_command("encrypt_excuse_texts", "--check", stdout=StringIO())

    out = StringIO()
    call_command("encrypt_excuse_texts", "--apply", stdout=out)
    assert "AbsenceActionLog.note: شُفّر 1" in out.getvalue()
    assert "AbsenceActionLog.note: 0" in out.getvalue()
    assert TEXT not in out.getvalue()
    assert _raw("action", action.pk).startswith(PREFIX)
    call_command("encrypt_excuse_texts", "--check", stdout=StringIO())


def test_save_all_batched_creates_then_updates_with_ciphertext(assessment, enrolled, teacher_user):
    sid = str(enrolled.pk)
    save_all_batched(assessment, {f"grade_{sid}": "10", f"notes_{sid}": TEXT}, teacher_user)
    row = StudentAssessmentGrade.objects.get(assessment=assessment, student=enrolled)
    assert _raw("grade", row.pk).startswith(PREFIX)
    assert row.notes == TEXT

    save_all_batched(assessment, {f"grade_{sid}": "12", f"notes_{sid}": TEXT + "!"}, teacher_user)
    row.refresh_from_db()
    assert _raw("grade", row.pk).startswith(PREFIX)
    assert TEXT not in _raw("grade", row.pk)
    assert row.notes == TEXT + "!"


def test_a_long_grade_note_is_trimmed_in_batch_and_single_paths(
    assessment, enrolled, teacher_user, class_group, school
):
    sid = str(enrolled.pk)
    save_all_batched(assessment, {f"grade_{sid}": "10", f"notes_{sid}": LONG}, teacher_user)
    row = StudentAssessmentGrade.objects.get(assessment=assessment, student=enrolled)
    assert len(row.notes) == GRADE_NOTE_MAX

    # الحفظُ الجماعيّ لصفٍّ قائم (bulk_update).
    save_all_batched(assessment, {f"grade_{sid}": "11", f"notes_{sid}": LONG + "ي"}, teacher_user)
    row.refresh_from_db()
    assert len(row.notes) == GRADE_NOTE_MAX

    # الحفظُ المفرد: إنشاءٌ لطالبٍ آخر ثمّ تعديل.
    other = UserFactory(full_name="طالب مصنّع آخر")
    StudentEnrollmentFactory(student=other, class_group=class_group)
    for _ in range(2):
        saved = GradeService.save_grade(
            assessment=assessment,
            student=other,
            grade=Decimal("9"),
            is_absent=False,
            notes=LONG,
            entered_by=teacher_user,
            recalc=False,
        )
        obj = saved[0] if isinstance(saved, tuple) else saved
        assert len(StudentAssessmentGrade.objects.get(pk=obj.pk).notes) == GRADE_NOTE_MAX


def test_a_long_guardian_note_is_trimmed(school, student_user, teacher_user, absent_day):
    obj = log_contact(
        student=student_user,
        school=school,
        absence_date=absent_day,
        outcome="no_answer",
        by=teacher_user,
        note=LONG,
    )
    assert len(GuardianContact.objects.get(pk=obj.pk).note) == 200


def test_correcting_without_changing_the_note_keeps_the_original_actor(
    action, principal_user, teacher_user, monkeypatch
):
    monkeypatch.setattr(followup, "has_capability", lambda user, key: True)
    monkeypatch.setattr(
        followup, "_scope", lambda user: SimpleNamespace(covers_student=lambda student_id: True)
    )
    original_at = action.acted_at

    log = followup.correct_action(principal_user, action.pk, status="partial")

    assert log.note == TEXT
    assert log.acted_by_id == teacher_user.pk
    assert log.acted_at == original_at


def test_erasing_the_followup_logs_empties_the_raw_note(school, student_user, action):
    summary = followup.erase_followup_logs(student_user, school=school)
    assert summary["actions"] == 1
    assert _raw("action", action.pk) == ""
