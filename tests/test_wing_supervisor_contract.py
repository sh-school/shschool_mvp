"""حارسة هجرة 0093: تلتقط ما كُتب في نافذة النشر وتعدّ ما بقي بلا تعيين، ولا توقف الهجرة.

تُستدعى الدالّة مباشرةً بحالة المشروع عند 0092، حيث النموذجُ التاريخيّ فيه `supervisor`
والعمودُ باقٍ في قاعدة الاختبار (التقليص: الحقل خرج من الحالة ولم يخرج العمود).
"""

import datetime as dt
import importlib
import logging

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from core.models import CustomUser
from tests.conftest import UserFactory

pytestmark = pytest.mark.django_db

YEAR = "2025-2026"
ROLE = "wing_supervisor"
WARNING = "wings left without supervisor assignment"


@pytest.fixture
def old_apps():
    """حالةُ المشروع عند 0092 — فيها `Wing.supervisor`."""
    executor = MigrationExecutor(connection)
    return executor.loader.project_state(("core", "0092_profile_drop_birth_date_column")).apps


@pytest.fixture
def guard():
    module = importlib.import_module("core.migrations.0093_wing_drop_supervisor_state")
    return module.guard_remaining_supervisors


def _wing(old_apps, school, code, supervisor=None):
    Wing = old_apps.get_model("core", "Wing")
    return Wing.objects.create(
        school_id=school.pk,
        code=code,
        name=code,
        academic_year=YEAR,
        supervisor_id=supervisor.pk if supervisor else None,
    )


def _assignments(old_apps, wing):
    Assignment = old_apps.get_model("core", "WingAssignment")
    return Assignment.objects.filter(wing_id=wing.pk, role=ROLE)


def _warned(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if WARNING in r.getMessage()]


def test_a_wing_with_a_supervisor_and_no_assignment_gets_one(old_apps, guard, school):
    owner = UserFactory(national_id="29000000002")
    wing = _wing(old_apps, school, "w1", owner)
    guard(old_apps, None)
    assert [a.user_id for a in _assignments(old_apps, wing)] == [owner.pk]


def test_running_the_guard_twice_does_not_duplicate(old_apps, guard, school):
    owner = UserFactory(national_id="29000000002")
    wing = _wing(old_apps, school, "w1", owner)
    guard(old_apps, None)
    guard(old_apps, None)
    assert _assignments(old_apps, wing).count() == 1


def test_a_clashing_wing_does_not_stop_the_guard_and_is_counted_without_names(
    old_apps, guard, school, caplog
):
    owner = UserFactory(national_id="29000000002")
    Assignment = old_apps.get_model("core", "WingAssignment")
    held = _wing(old_apps, school, "a1", owner)
    Assignment.objects.create(
        wing_id=held.pk, role=ROLE, user_id=owner.pk, start_date=dt.date(2025, 9, 1)
    )
    clash = _wing(old_apps, school, "a2", owner)

    with caplog.at_level(logging.WARNING):
        guard(old_apps, None)

    assert not _assignments(old_apps, clash).exists()
    messages = _warned(caplog)
    assert len(messages) == 1
    assert messages[0].endswith(": 1")
    assert str(owner.pk) not in messages[0]
    assert owner.full_name not in messages[0]


def test_a_wing_without_a_supervisor_is_not_counted(old_apps, guard, school, caplog):
    wing = _wing(old_apps, school, "w1")
    with caplog.at_level(logging.WARNING):
        guard(old_apps, None)
    assert _warned(caplog) == []
    assert not _assignments(old_apps, wing).exists()


def test_deleting_a_user_still_named_in_the_column_does_not_fail(school):
    from core.models import Wing

    owner = UserFactory(national_id="29000000002")
    wing = Wing.objects.create(school=school, code="w1", name="w1", academic_year=YEAR)
    with connection.cursor() as cursor:
        cursor.execute("UPDATE core_wing SET supervisor_id = %s WHERE id = %s", [owner.pk, wing.pk])
    owner.delete()
    assert not CustomUser.objects.filter(pk=owner.pk).exists()
