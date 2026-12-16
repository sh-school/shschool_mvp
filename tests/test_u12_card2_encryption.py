"""W-20261216-004 (U-12، البطاقة 2): تشفير الحقول النصية الخمسة في حادثة الاختبار ExamIncident.

بياناتُ الاختبار مصنَّعة كلُّها (PDPPL)، ولا يُطبع نصٌّ؛ الأعدادُ وحدها.
"""

import importlib
from io import StringIO
from types import SimpleNamespace

import pytest
from django.apps import apps as real_apps
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.template.loader import render_to_string

from behavior.models import BehaviorInfraction
from core.encryption_sweep import FIELDS, count_plaintext
from core.fields import encrypted_field_names
from exam_control.admin import ExamIncidentAdmin
from exam_control.models import ExamIncident, ExamSession
from exam_control.services import ExamControlService

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

PREFIX = "gAAAAA"
FIELD_NAMES = ("description", "injuries", "action_taken", "attachments", "recommendations")
MIGRATION = importlib.import_module("exam_control.migrations.0007_encrypt_incident_texts")


def _text(field: str) -> str:
    return f"نصٌّ-مصنَّع-{field}-للتشفير-فقط"


@pytest.fixture
def exam(school, principal_user):
    return ExamSession.objects.create(
        school=school,
        name="اختبارات نهاية الفصل الأول",
        session_type="final",
        academic_year="2026-2027",
        start_date="2026-12-06",
        end_date="2026-12-15",
        created_by=principal_user,
    )


@pytest.fixture
def incident(school, exam, principal_user):
    return ExamControlService.add_incident(
        session=exam,
        school=school,
        reported_by=principal_user,
        incident_type="other",
        severity=1,
        **{f: _text(f) for f in FIELD_NAMES},
    )


def _raw(pk, field):
    with connection.cursor() as cur:
        cur.execute(
            f"SELECT {field} FROM exam_control_examincident WHERE id = %s",  # noqa: S608
            [pk],
        )
        return cur.fetchone()[0]


def _set_raw(pk, field, value):
    with connection.cursor() as cur:
        cur.execute(
            f"UPDATE exam_control_examincident SET {field} = %s WHERE id = %s",  # noqa: S608
            [value, pk],
        )


@pytest.mark.parametrize("field", FIELD_NAMES)
def test_the_raw_value_is_ciphertext_and_the_orm_returns_the_text(incident, field):
    raw = _raw(incident.pk, field)
    assert raw.startswith(PREFIX)
    assert _text(field) not in raw
    assert getattr(ExamIncident.objects.get(pk=incident.pk), field) == _text(field)


def test_the_five_fields_are_registered_and_rotated():
    registered = {
        f
        for app, name, fields in FIELDS
        if (app, name) == ("exam_control", "ExamIncident")
        for f in fields
    }
    assert registered == set(FIELD_NAMES)
    assert set(FIELD_NAMES) <= set(encrypted_field_names(ExamIncident))


def test_migration_encrypts_a_plain_row_then_reverse_restores_it_whole(incident):
    schema = SimpleNamespace(connection=connection, quote_name=connection.ops.quote_name)
    for f in FIELD_NAMES:
        _set_raw(incident.pk, f, _text(f))

    MIGRATION.encrypt_existing(real_apps, schema)
    for f in FIELD_NAMES:
        assert _raw(incident.pk, f).startswith(PREFIX)
    assert ExamIncident.objects.get(pk=incident.pk).description == _text("description")

    MIGRATION.decrypt_existing(real_apps, schema)
    for f in FIELD_NAMES:
        assert _raw(incident.pk, f) == _text(f)


def test_command_preview_counts_without_writing_then_apply_and_check(incident):
    _set_raw(incident.pk, "description", _text("description"))

    out = StringIO()
    call_command("encrypt_excuse_texts", stdout=out)
    assert "ExamIncident.description: 1" in out.getvalue()
    assert _text("description") not in out.getvalue()
    assert _raw(incident.pk, "description") == _text("description")  # المعاينة لم تكتب

    with pytest.raises(CommandError):
        call_command("encrypt_excuse_texts", "--check", stdout=StringIO())

    call_command("encrypt_excuse_texts", "--apply", stdout=StringIO())
    assert _raw(incident.pk, "description").startswith(PREFIX)
    assert count_plaintext(ExamIncident, "description") == 0
    call_command("encrypt_excuse_texts", "--check", stdout=StringIO())


def test_the_pdf_report_shows_the_plain_text_of_the_five_fields(incident, principal_user):
    html = render_to_string(
        "exam_control/pdf/incident_report.html",
        {
            "incident": ExamIncident.objects.get(pk=incident.pk),
            "generated_at": incident.incident_time,
            "generated_by": principal_user,
        },
    )
    for f in FIELD_NAMES:
        assert _text(f) in html
    assert PREFIX not in html


def test_a_cheating_incident_links_a_plain_behavior_description(
    school, exam, principal_user, student_user
):
    incident = ExamControlService.add_incident(
        session=exam,
        school=school,
        reported_by=principal_user,
        incident_type="cheating",
        severity=1,
        description=_text("description"),
        student=student_user,
    )
    infraction = BehaviorInfraction.objects.get(pk=incident.behavior_link_id)
    assert infraction.description.startswith("غش في اختبار")
    assert PREFIX not in infraction.description


def test_the_admin_does_not_search_the_encrypted_description():
    assert "description" not in ExamIncidentAdmin.search_fields
    assert "student__full_name" in ExamIncidentAdmin.search_fields
