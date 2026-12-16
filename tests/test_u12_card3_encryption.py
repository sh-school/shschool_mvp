"""W-20261216-005 (U-12، البطاقة 3): تشفير بيان العذر StudentAttendance.excuse_notes.

بياناتُ الاختبار مصنَّعة كلُّها (PDPPL)، ولا يُطبع نصٌّ؛ الأعدادُ وحدها.
"""

import datetime as dt
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from core.encryption_sweep import FIELDS, count_plaintext, sweep
from core.fields import encrypted_field_names
from operations.models import Session, StudentAttendance, Subject
from student_affairs.followup_selectors import tardiness_rows

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

PREFIX = "gAAAAA"
TEXT = "بيانٌ-مصنَّع-للعذر-للتشفير-فقط"


@pytest.fixture
def row(school, class_group, teacher_user, student_user):
    subject = Subject.objects.create(school=school, name_ar="الرياضيات", code="MATH")
    session = Session.objects.create(
        school=school,
        class_group=class_group,
        teacher=teacher_user,
        subject=subject,
        date=timezone.localdate(),
        start_time=dt.time(8, 0),
        end_time=dt.time(8, 45),
        status="scheduled",
    )
    return StudentAttendance.objects.create(
        session=session,
        student=student_user,
        school=school,
        status="late",
        late_minutes=5,
        tardiness_recorded_at=timezone.now(),
        excuse_notes=TEXT,
    )


def _raw(pk):
    with connection.cursor() as cur:
        cur.execute("SELECT excuse_notes FROM operations_studentattendance WHERE id = %s", [pk])
        return cur.fetchone()[0]


def _set_raw(pk, value):
    with connection.cursor() as cur:
        cur.execute(
            "UPDATE operations_studentattendance SET excuse_notes = %s WHERE id = %s",
            [value, pk],
        )


def _updated_raw(pk):
    return StudentAttendance.objects.filter(pk=pk).values_list("updated_at", flat=True).get()


def test_the_raw_value_is_ciphertext_and_the_orm_returns_the_text(row):
    raw = _raw(row.pk)
    assert raw.startswith(PREFIX)
    assert TEXT not in raw
    assert StudentAttendance.objects.get(pk=row.pk).excuse_notes == TEXT


def test_an_empty_statement_stays_empty_raw(row):
    row.excuse_notes = ""
    row.save(update_fields=["excuse_notes"])
    assert _raw(row.pk) == ""


def test_the_field_is_rotated_with_the_key():
    assert "excuse_notes" in encrypted_field_names(StudentAttendance)


def test_sweep_encrypts_a_plain_row_keeps_updated_at_and_second_run_is_zero(row):
    _set_raw(row.pk, TEXT)
    before = _updated_raw(row.pk)

    assert sweep(StudentAttendance, ("excuse_notes",)) == {"excuse_notes": 1}
    assert _raw(row.pk).startswith(PREFIX)
    assert StudentAttendance.objects.get(pk=row.pk).excuse_notes == TEXT
    assert _updated_raw(row.pk) == before

    assert sweep(StudentAttendance, ("excuse_notes",)) == {"excuse_notes": 0}


def test_sweep_does_not_touch_an_empty_row(row):
    _set_raw(row.pk, "")
    assert sweep(StudentAttendance, ("excuse_notes",)) == {"excuse_notes": 0}
    assert _raw(row.pk) == ""


def test_sweep_locks_the_row_on_postgres(row):
    if connection.vendor != "postgresql":
        pytest.skip("القفلُ على PostgreSQL وحده")
    _set_raw(row.pk, TEXT)
    with CaptureQueriesContext(connection) as ctx:
        sweep(StudentAttendance, ("excuse_notes",))
    assert any("FOR UPDATE" in q["sql"] for q in ctx.captured_queries)


def test_command_preview_counts_without_writing_then_apply_prints_the_count_and_check(row):
    _set_raw(row.pk, TEXT)

    out = StringIO()
    call_command("encrypt_excuse_texts", stdout=out)
    assert "StudentAttendance.excuse_notes: 1" in out.getvalue()
    assert TEXT not in out.getvalue()
    assert _raw(row.pk) == TEXT  # المعاينة لم تكتب

    with pytest.raises(CommandError):
        call_command("encrypt_excuse_texts", "--check", stdout=StringIO())

    out = StringIO()
    call_command("encrypt_excuse_texts", "--apply", stdout=out)
    assert "StudentAttendance.excuse_notes: شُفّر 1" in out.getvalue()
    assert "StudentAttendance.excuse_notes: 0" in out.getvalue()
    assert TEXT not in out.getvalue()
    assert _raw(row.pk).startswith(PREFIX)
    assert count_plaintext(StudentAttendance, "excuse_notes") == 0

    out = StringIO()
    call_command("encrypt_excuse_texts", "--apply", stdout=out)
    assert "StudentAttendance.excuse_notes: شُفّر 0" in out.getvalue()
    call_command("encrypt_excuse_texts", "--check", stdout=StringIO())


def test_the_tardiness_list_shows_the_plain_text(row, principal_user):
    rows = tardiness_rows(principal_user, {})
    assert [r["notes"] for r in rows] == [TEXT]


def test_deleting_the_tardiness_clears_the_raw_statement(client_as, principal_user, row):
    response = client_as(principal_user).post(
        reverse("student_affairs:tardiness_delete", args=[row.pk])
    )
    assert response.status_code == 302
    assert _raw(row.pk) == ""


def test_the_full_u12_registry_has_twelve_fields():
    registry = {(app, name, f) for app, name, fields in FIELDS for f in fields}
    # احتواءٌ لا مساواةُ عدد: تلحقها حقولُ البطاقات اللاحقة.
    assert len(registry) >= 12
    assert ("operations", "StudentAttendance", "excuse_notes") in registry
    assert sum(len(fields) for _a, _n, fields in FIELDS) >= 12
