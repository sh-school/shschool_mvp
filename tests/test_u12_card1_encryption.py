"""W-20261214-001 (U-12، البطاقة 1): تشفيرُ نصوص الأعذار الستّة وإيقافُ كتابتها في سجلّ التدقيق.

بياناتُ الاختبار مصنَّعة كلُّها (PDPPL)، ولا يُطبع نصٌّ.
"""

import datetime as dt
import importlib
from io import StringIO
from types import SimpleNamespace

import pytest
from django.apps import apps as real_apps
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection

from core.encryption_sweep import FIELDS, count_plaintext, plaintext_pks, sweep
from core.fields import encrypted_field_names
from core.models import AuditLog
from operations import excuses
from operations import tardiness_excuse_services as tardiness_service
from operations.models import (
    AbsenceExcuse,
    ExcusedExit,
    ExitPermit,
    Session,
    StudentAttendance,
    Subject,
    TardinessExcuse,
)

pytestmark = pytest.mark.django_db

DAY = dt.date(2026, 9, 14)
TEXT = "نصٌّ-مصنَّع-للتشفير-فقط"
PREFIX = "gAAAAA"
MIGRATION = importlib.import_module("operations.migrations.0105_encrypt_excuse_texts")


@pytest.fixture
def rows(school, class_group, teacher_user, student_user):
    """صفٌّ واحدٌ لكلّ نموذجٍ من الأربعة، بنصٍّ مصنَّعٍ في كلّ حقل."""
    subject = Subject.objects.create(school=school, name_ar="الرياضيات", code="MATH")
    session = Session.objects.create(
        school=school,
        class_group=class_group,
        teacher=teacher_user,
        subject=subject,
        date=DAY,
        start_time=dt.time(8, 0),
        end_time=dt.time(8, 45),
        status="scheduled",
    )
    attendance = StudentAttendance.objects.create(
        session=session, student=student_user, school=school, status="late", late_minutes=5
    )
    return {
        "AbsenceExcuse": AbsenceExcuse.objects.create(
            school=school,
            student=student_user,
            date_from=DAY,
            date_to=DAY,
            kind="medical",
            status="accepted",
            notes=TEXT,
            override_reason=TEXT,
            rejection_reason=TEXT,
        ),
        "TardinessExcuse": TardinessExcuse.objects.create(
            school=school, attendance=attendance, reason=TEXT
        ),
        "ExcusedExit": ExcusedExit.objects.create(
            school=school,
            student=student_user,
            starts_on=DAY,
            ends_on=DAY,
            set_by_role="supervisor",
            reason=TEXT,
        ),
        "ExitPermit": ExitPermit.objects.create(
            school=school,
            student=student_user,
            class_group=class_group,
            sequence=1,
            reason="medical",
            note=TEXT,
        ),
    }


def _raw(model, pk, field):
    with connection.cursor() as cur:
        cur.execute(
            f"SELECT {field} FROM {model._meta.db_table} WHERE {model._meta.pk.column} = %s",  # noqa: S608
            [pk],
        )
        return cur.fetchone()[0]


def _set_raw(model, pk, field, value):
    with connection.cursor() as cur:
        cur.execute(
            f"UPDATE {model._meta.db_table} SET {field} = %s WHERE {model._meta.pk.column} = %s",  # noqa: S608
            [value, pk],
        )


def _cases():
    """حقولُ البطاقة 1 وحدها (تُشتقّ من الهجرة لا من السجلّ المشترك)."""
    return [(name, f) for name, f, _cut in MIGRATION._COLUMNS]


@pytest.mark.parametrize(("name", "field"), _cases())
def test_the_raw_value_is_ciphertext_and_the_orm_returns_the_text(rows, name, field):
    row = rows[name]
    model = type(row)
    raw = _raw(model, row.pk, field)
    assert raw.startswith(PREFIX)
    assert TEXT not in raw
    assert getattr(model.objects.get(pk=row.pk), field) == TEXT


def test_the_registry_holds_the_six_fields():
    registered = {(name, f) for app, name, fields in FIELDS if app == "operations" for f in fields}
    assert registered >= {
        ("AbsenceExcuse", "notes"),
        ("AbsenceExcuse", "override_reason"),
        ("AbsenceExcuse", "rejection_reason"),
        ("TardinessExcuse", "reason"),
        ("ExcusedExit", "reason"),
        ("ExitPermit", "note"),
    }


@pytest.mark.parametrize(("name", "field"), _cases())
def test_key_rotation_sees_every_field(name, field):
    assert field in encrypted_field_names(real_apps.get_model("operations", name))


def test_sweep_encrypts_plain_rows_once_and_leaves_ciphertext_and_blanks(rows):
    permit = rows["ExitPermit"]
    other = rows["ExcusedExit"]
    _set_raw(ExitPermit, permit.pk, "note", TEXT)  # صريح
    cipher_before = _raw(ExcusedExit, other.pk, "reason")
    _set_raw(ExitPermit, permit.pk, "note", TEXT)
    assert plaintext_pks(ExitPermit, "note", 500) == [permit.pk]

    assert sweep(ExitPermit, ["note"]) == {"note": 1}
    assert _raw(ExitPermit, permit.pk, "note").startswith(PREFIX)
    assert ExitPermit.objects.get(pk=permit.pk).note == TEXT
    # الثاني لا يجد شيئاً، والمشفَّرُ في نموذجٍ آخر لم يتغيّر
    assert sweep(ExitPermit, ["note"]) == {"note": 0}
    assert sweep(ExcusedExit, ["reason"]) == {"reason": 0}
    assert _raw(ExcusedExit, other.pk, "reason") == cipher_before


def test_sweep_does_not_touch_blank_rows(rows):
    permit = rows["ExitPermit"]
    _set_raw(ExitPermit, permit.pk, "note", "")
    assert count_plaintext(ExitPermit, "note") == 0
    assert sweep(ExitPermit, ["note"]) == {"note": 0}
    assert _raw(ExitPermit, permit.pk, "note") == ""


def test_sweep_runs_in_small_batches(rows):
    _set_raw(AbsenceExcuse, rows["AbsenceExcuse"].pk, "notes", TEXT)
    assert sweep(AbsenceExcuse, ["notes"], batch=1) == {"notes": 1}


def test_command_preview_writes_nothing_and_check_fails_until_applied(rows):
    permit = rows["ExitPermit"]
    _set_raw(ExitPermit, permit.pk, "note", TEXT)

    out = StringIO()
    call_command("encrypt_excuse_texts", stdout=out)
    assert "ExitPermit.note: 1" in out.getvalue()
    assert TEXT not in out.getvalue()
    assert _raw(ExitPermit, permit.pk, "note") == TEXT  # المعاينة لم تكتب

    with pytest.raises(CommandError):
        call_command("encrypt_excuse_texts", "--check", stdout=StringIO())

    out = StringIO()
    call_command("encrypt_excuse_texts", "--apply", stdout=out)
    assert "ExitPermit.note: 0" in out.getvalue()
    assert _raw(ExitPermit, permit.pk, "note").startswith(PREFIX)
    call_command("encrypt_excuse_texts", "--check", stdout=StringIO())


def test_migration_encrypts_then_reverse_restores_plain_and_truncates(rows):
    schema = SimpleNamespace(connection=connection, quote_name=connection.ops.quote_name)
    tard = rows["TardinessExcuse"]
    permit = rows["ExitPermit"]
    long_text = "ع" * 400
    TardinessExcuse.objects.filter(pk=tard.pk).update(reason=long_text)  # مشفَّر بالطول 400
    _set_raw(ExitPermit, permit.pk, "note", TEXT)  # صريح قبل الهجرة

    MIGRATION.encrypt_existing(real_apps, schema)
    assert _raw(ExitPermit, permit.pk, "note").startswith(PREFIX)
    assert ExitPermit.objects.get(pk=permit.pk).note == TEXT

    MIGRATION.decrypt_existing(real_apps, schema)
    assert _raw(ExitPermit, permit.pk, "note") == TEXT
    assert _raw(TardinessExcuse, tard.pk, "reason") == long_text[:300]
    assert _raw(AbsenceExcuse, rows["AbsenceExcuse"].pk, "notes") == TEXT


def _changes(model_name="other"):
    return [log.changes for log in AuditLog.objects.filter(model_name=model_name)]


def _dump(logs) -> str:
    return " ".join(str(c) for c in logs)


@pytest.fixture
def pending(school, student_user, teacher_user):
    return AbsenceExcuse.objects.create(
        school=school,
        student=student_user,
        date_from=DAY,
        date_to=DAY,
        kind="medical",
        status="pending",
        granted_by=teacher_user,
    )


def test_audit_never_carries_the_reason_on_accept(pending, principal_user, rows):
    # القبول يشترط غيابًا بلا عذرٍ في المدّة
    StudentAttendance.objects.filter(pk=rows["TardinessExcuse"].attendance_id).update(
        status="absent", excuse_type=""
    )
    excuses.approve_excuse(pending, by=principal_user, reason=TEXT)
    dump = _dump(AuditLog.objects.values_list("changes", flat=True))
    assert TEXT not in dump
    assert "'has_reason': True" in dump


def test_audit_never_carries_the_reason_on_reject(pending, principal_user):
    excuses.reject_excuse(pending, by=principal_user, reason=TEXT)
    dump = _dump(AuditLog.objects.values_list("changes", flat=True))
    assert TEXT not in dump
    assert "'has_reason': True" in dump


def test_audit_never_carries_the_reason_on_revoke(pending, principal_user):
    excuses.revoke_excuse(pending, by=principal_user, reason=TEXT)
    dump = _dump(AuditLog.objects.values_list("changes", flat=True))
    assert TEXT not in dump
    assert "'has_reason': True" in dump


def test_audit_never_carries_the_reason_on_a_tardiness_excuse(school, teacher_user, rows):
    attendance = rows["TardinessExcuse"].attendance
    TardinessExcuse.objects.filter(attendance=attendance).delete()
    tardiness_service.grant(school, teacher_user, attendance.pk, TEXT, today=DAY)
    dump = _dump(AuditLog.objects.values_list("changes", flat=True))
    assert TEXT not in dump
    assert "'has_reason': True" in dump
