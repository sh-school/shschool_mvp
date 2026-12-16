"""W-20261216-007 (U-12، البطاقة 5): تشفير سبعة حقولٍ حرّةٍ من جنس الأعذار والقرارات.

StaffAttendance.accepted_excuse وPermitRequest.reason وLeaveRequest.rejection_reason
وTeacherAbsence.reason_notes وClassExit.followup_reason وExamDeprivation.note وExamMisconduct.note.
بياناتُ الاختبار مصنَّعةٌ كلُّها (PDPPL)، ولا يُطبع نصٌّ؛ الأعدادُ وحدَها.

[LEGAL] قبولُ العذر (م-7) لا يقبله إلّا المديرُ أو من ينوب عنه، ويُسجَّل «مع العذر سببُه ومن قبله
ووقتُ القبول»؛ فإعادةُ الرصد بالعذر نفسه لا تُعدّ قبولًا جديدًا.
المصدر: docs/compliance/staff_attendance_spec.md م-7

[LEGAL] قرارُ الحرمان والغشّ في الاختبار يسجّله فريقُ إدارة سلوك الطلبة، وملاحظتُه نصٌّ حرٌّ.
المصدر: AAdocs/ministry_data/2026_2027/08_conduct_policy_2026.md م3.4.1.2
"""

import datetime as dt
import importlib
from io import StringIO
from types import SimpleNamespace

import pytest
from django.apps import apps as django_apps
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection

import staff_affairs.attendance as attendance_module
from assessments.models import ExamDeprivation, ExamMisconduct
from core.domain.grades import CANCEL_BASIS_CHOICES, GATE_CHOICES
from core.encryption_sweep import FIELDS, count_plaintext, sweep
from core.fields import encrypted_field_names
from operations.exit_card import refer_to_followup
from operations.models import ClassExit, Session, Subject, TeacherAbsence
from staff_affairs.attendance import StaffAttendanceService
from staff_affairs.models import LeaveRequest, PermitRequest, StaffAttendance
from tests.conftest import MembershipFactory, RoleFactory, UserFactory

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

PREFIX = "gAAAAA"
TEXT = "نصٌّ-مصنَّع-للتشفير-فقط"
LONG = "ن" * 600

#: السبعة: (المفتاح، النموذج، الحقل، الجدول، قصُّ التراجع، هجرةُ التراجع).
_SPECS = (
    (
        "excuse",
        StaffAttendance,
        "accepted_excuse",
        "staff_affairs_staffattendance",
        300,
        "staff_affairs.migrations.0011_encrypt_excuse_and_permit_texts",
    ),
    (
        "permit",
        PermitRequest,
        "reason",
        "staff_affairs_permitrequest",
        500,
        "staff_affairs.migrations.0011_encrypt_excuse_and_permit_texts",
    ),
    (
        "leave",
        LeaveRequest,
        "rejection_reason",
        "staff_affairs_leaverequest",
        None,
        "staff_affairs.migrations.0011_encrypt_excuse_and_permit_texts",
    ),
    (
        "absence",
        TeacherAbsence,
        "reason_notes",
        "operations_teacherabsence",
        None,
        "operations.migrations.0108_encrypt_absence_and_exit_reasons",
    ),
    (
        "exit",
        ClassExit,
        "followup_reason",
        "operations_classexit",
        None,
        "operations.migrations.0108_encrypt_absence_and_exit_reasons",
    ),
    (
        "deprivation",
        ExamDeprivation,
        "note",
        "assessments_examdeprivation",
        300,
        "assessments.migrations.0022_encrypt_exam_decision_notes",
    ),
    (
        "misconduct",
        ExamMisconduct,
        "note",
        "assessments_exammisconduct",
        300,
        "assessments.migrations.0022_encrypt_exam_decision_notes",
    ),
)
_BY_KIND = {s[0]: s for s in _SPECS}
_KINDS = [s[0] for s in _SPECS]


def _raw(kind, pk):
    _k, _model, col, table, _cut, _mod = _BY_KIND[kind]
    with connection.cursor() as cur:
        cur.execute(f"SELECT {col} FROM {table} WHERE id = %s", [pk])  # noqa: S608
        return cur.fetchone()[0]


def _set_raw(kind, pk, value):
    _k, _model, col, table, _cut, _mod = _BY_KIND[kind]
    with connection.cursor() as cur:
        cur.execute(f"UPDATE {table} SET {col} = %s WHERE id = %s", [value, pk])  # noqa: S608


@pytest.fixture
def staff(school):
    user = UserFactory(full_name="موظف اصطناعي", employee_number="T-0501")
    MembershipFactory(user=user, school=school, role=RoleFactory(school=school, name="teacher"))
    return user


@pytest.fixture
def session(school, class_group, teacher_user):
    subject = Subject.objects.create(school=school, name_ar="الرياضيات", code="MATH")
    return Session.objects.create(
        school=school,
        class_group=class_group,
        teacher=teacher_user,
        subject=subject,
        date=dt.date(2026, 9, 6),
        start_time=dt.time(8, 0),
        end_time=dt.time(8, 45),
        status="scheduled",
    )


@pytest.fixture
def rows(school, staff, teacher_user, student_user, session):
    day = dt.date(2026, 2, 1)
    return {
        "excuse": StaffAttendance.objects.create(
            school=school,
            staff=staff,
            date=day,
            status="late",
            check_in=dt.time(9, 30),
            accepted_excuse=TEXT,
        ),
        "permit": PermitRequest.objects.create(
            school=school,
            staff=staff,
            permit_type="late_arrival",
            date=day,
            start_time=dt.time(7, 0),
            end_time=dt.time(8, 0),
            duration_minutes=60,
            reason=TEXT,
        ),
        "leave": LeaveRequest.objects.create(
            school=school,
            staff=staff,
            leave_type="sick",
            start_date=dt.date(2026, 6, 1),
            end_date=dt.date(2026, 6, 3),
            days_count=3,
            reason="سببٌ مصنَّع",
            rejection_reason=TEXT,
        ),
        "absence": TeacherAbsence.objects.create(
            school=school, teacher=teacher_user, date=day, reason_notes=TEXT
        ),
        "exit": ClassExit.objects.create(
            school=school,
            session=session,
            student=student_user,
            destination=ClassExit.CURRENT_DESTINATIONS[0][0],
            left_at=dt.datetime(2026, 9, 6, 8, 10, tzinfo=dt.UTC),
            followup_reason=TEXT,
        ),
        "deprivation": ExamDeprivation.objects.create(
            school=school,
            student=student_user,
            gate=GATE_CHOICES[0][0],
            decided_on=day,
            note=TEXT,
        ),
        "misconduct": ExamMisconduct.objects.create(
            school=school,
            student=student_user,
            kind=ExamMisconduct.KIND_CANCELLED,
            basis=CANCEL_BASIS_CHOICES[0][0],  # القيد يوجب سندًا للإلغاء
            decided_on=day,
            note=TEXT,
        ),
    }


@pytest.mark.parametrize("kind", _KINDS)
def test_the_raw_value_is_ciphertext_and_the_orm_returns_the_text(rows, kind):
    _k, model, col, _table, _cut, _mod = _BY_KIND[kind]
    pk = rows[kind].pk
    raw = _raw(kind, pk)
    assert raw.startswith(PREFIX)
    assert TEXT not in raw
    assert getattr(model.objects.get(pk=pk), col) == TEXT


@pytest.mark.parametrize("kind", [k for k in _KINDS if k != "permit"])
def test_an_empty_value_stays_empty_raw(rows, kind):
    _k, model, col, _table, _cut, _mod = _BY_KIND[kind]
    model._base_manager.filter(pk=rows[kind].pk).update(**{col: ""})
    assert _raw(kind, rows[kind].pk) == ""
    assert count_plaintext(model, col) == 0


def test_the_seven_fields_are_in_the_registry_and_rotated():
    registry = {(model.__name__, col) for _a, model, fields in _resolved() for col in fields}
    for _k, model, col, _table, _cut, _mod in _SPECS:
        assert (model.__name__, col) in registry
        assert col in encrypted_field_names(model)


def _resolved():
    return [(app, django_apps.get_model(app, name), fields) for app, name, fields in FIELDS]


@pytest.mark.parametrize("kind", _KINDS)
def test_sweep_encrypts_an_explicit_row(rows, kind):
    _k, model, col, _table, _cut, _mod = _BY_KIND[kind]
    _set_raw(kind, rows[kind].pk, TEXT)
    assert sweep(model, (col,)) == {col: 1}
    assert _raw(kind, rows[kind].pk).startswith(PREFIX)
    assert getattr(model.objects.get(pk=rows[kind].pk), col) == TEXT
    assert sweep(model, (col,)) == {col: 0}


@pytest.mark.parametrize("kind", _KINDS)
def test_the_reverse_migration_decrypts_and_trims(rows, kind):
    _k, model, col, _table, cut, module = _BY_KIND[kind]
    pk = rows[kind].pk
    model._base_manager.filter(pk=pk).update(**{col: LONG})
    assert _raw(kind, pk).startswith(PREFIX)

    editor = SimpleNamespace(connection=connection, quote_name=connection.ops.quote_name)
    importlib.import_module(module).decrypt_existing(django_apps, editor)

    raw = _raw(kind, pk)
    assert not raw.startswith(PREFIX)
    assert raw == (LONG if cut is None else LONG[:cut])


def test_command_preview_apply_and_check(rows):
    for kind in _KINDS:
        _set_raw(kind, rows[kind].pk, TEXT)
    labels = [f"{model.__name__}.{col}" for _k, model, col, *_ in _SPECS]

    out = StringIO()
    call_command("encrypt_excuse_texts", stdout=out)
    for label in labels:
        assert f"{label}: 1" in out.getvalue()
    assert TEXT not in out.getvalue()
    assert _raw("excuse", rows["excuse"].pk) == TEXT  # المعاينةُ لم تكتب

    with pytest.raises(CommandError):
        call_command("encrypt_excuse_texts", "--check", stdout=StringIO())

    out = StringIO()
    call_command("encrypt_excuse_texts", "--apply", stdout=out)
    for label in labels:
        assert f"{label}: شُفّر 1" in out.getvalue()
        assert f"{label}: 0" in out.getvalue()
    assert TEXT not in out.getvalue()
    for kind in _KINDS:
        assert _raw(kind, rows[kind].pk).startswith(PREFIX)
    call_command("encrypt_excuse_texts", "--check", stdout=StringIO())


def test_re_marking_with_the_same_excuse_is_not_a_new_acceptance(
    school, principal_user, staff, monkeypatch
):
    """م-7: الرصدُ الثاني بالعذر نفسه يُبقي من قَبِل ووقتَ القبول كما كانا."""
    from django.utils import timezone

    clock = {"now": dt.datetime(2026, 2, 15, 12, 0)}
    monkeypatch.setattr(
        attendance_module,
        "_now",
        lambda: timezone.localtime(timezone.make_aware(clock["now"])),
        raising=False,
    )
    args = {
        "school": school,
        "staff": staff,
        "day": dt.date(2026, 2, 1),
        "status": "late",
        "actor": principal_user,
        "check_in": dt.time(9, 30),
        "accepted_excuse": TEXT,
    }
    first = StaffAttendanceService.mark(**args)
    clock["now"] = dt.datetime(2026, 2, 15, 13, 0)
    second = StaffAttendanceService.mark(**args)

    assert second.pk == first.pk
    assert second.excuse_accepted_by_id == first.excuse_accepted_by_id == principal_user.pk
    assert second.excuse_accepted_at == first.excuse_accepted_at
    assert _raw("excuse", first.pk).startswith(PREFIX)
    assert StaffAttendance.objects.get(pk=first.pk).accepted_excuse == TEXT


def test_refer_to_followup_stores_ciphertext(rows, teacher_user):
    exit_ = rows["exit"]
    ClassExit.objects.filter(pk=exit_.pk).update(followup_reason="")
    assert refer_to_followup(exit_, TEXT, teacher_user) is True
    assert _raw("exit", exit_.pk).startswith(PREFIX)
    assert TEXT not in _raw("exit", exit_.pk)
    assert ClassExit.objects.get(pk=exit_.pk).followup_reason == TEXT
