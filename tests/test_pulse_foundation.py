"""أساسُ «سؤال الأسبوع» (PUL-01): إجاباتٌ مجهولة، وإخفاءٌ لفئةٍ دون خمسة، وبصمةٌ أسبوعيّة، واحتفاظ، وRLS."""

import importlib
from datetime import date, datetime, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import DateTimeField
from django.utils import timezone

from core.models import AuditLog, Membership, Role
from governance.retention import RULES
from pulse import services
from pulse.categories import (
    CATEGORIES,
    EXCLUDED_ROLES,
    MIN_GROUP,
    ROLE_CATEGORY,
)
from pulse.models import PulseAnswer, PulseConsent, PulseQuestion, PulseWeeklyMark
from tests.conftest import SchoolFactory, UserFactory

pytestmark = pytest.mark.django_db

TODAY = date(2026, 12, 9)
WEEK = services.week_start_of(TODAY)
NEXT_TODAY = TODAY + timedelta(days=7)
NEXT_WEEK = services.week_start_of(NEXT_TODAY)
KEY = "اختبار-مفتاح-بصمة-وهميّ"


@pytest.fixture(autouse=True)
def _pulse_on(settings):
    settings.PULSE_ENABLED = True
    settings.PULSE_FINGERPRINT_KEY = KEY


def _staff(school, role="teacher", consent=True):
    user = UserFactory()
    role_obj, _ = Role.objects.get_or_create(school=school, name=role)
    Membership.objects.create(user=user, school=school, role=role_obj, is_active=True)
    if consent:
        services.give_consent(user, remind=False, disclosure_version="v-test")
    return user


def _question(school, category="", week=WEEK, **kw):
    return PulseQuestion.objects.create(
        school=school, week_start=week, category=category, text="سؤال تجريبي", **kw
    )


def _group(school, size, role="teacher"):
    """يُنشئ `size` مستخدمين بالدور (الأوّلُ يُعاد)."""
    users = [_staff(school, role) for _ in range(size)]
    return users[0]


def _submit(user, question, today=TODAY, **kw):
    kw.setdefault("score", 3)
    return services.submit_answer(user, question, today=today, **kw)


# ── 1. حارسُ الهويّة ──────────────────────────────────────────────────


@pytest.mark.parametrize("model", [PulseAnswer, PulseWeeklyMark])
def test_anonymous_models_have_no_user_link_and_no_time(model):
    for field in model._meta.get_fields():
        related = getattr(field, "related_model", None)
        assert related is None or related._meta.label != "core.CustomUser", field.name
        assert not isinstance(field, DateTimeField), field.name
        assert not getattr(field, "auto_now", False), field.name
        assert not getattr(field, "auto_now_add", False), field.name


# ── 2. جدولُ الأدوار ───────────────────────────────────────────────────


def test_every_role_is_excluded_or_in_exactly_one_category():
    names = {name for name, _ in Role.ROLES}
    assert EXCLUDED_ROLES <= names
    for name in names - EXCLUDED_ROLES:
        assert ROLE_CATEGORY.get(name) in CATEGORIES, name
    assert not (set(ROLE_CATEGORY) & EXCLUDED_ROLES)
    assert set(ROLE_CATEGORY) <= names


@pytest.mark.parametrize("role", sorted(EXCLUDED_ROLES))
def test_excluded_roles_are_refused(role):
    school = SchoolFactory()
    user = _staff(school, role)
    with pytest.raises(ValidationError):
        _submit(user, _question(school))


# ── 3. مرّةٌ في الأسبوع ───────────────────────────────────────────────


def test_one_answer_per_week_then_next_week_is_accepted():
    school = SchoolFactory()
    user = _staff(school)
    assert _submit(user, _question(school)).score == 3
    with pytest.raises(ValidationError):
        _submit(user, _question(school))
    assert PulseAnswer.objects.count() == 1
    assert _submit(user, _question(school, week=NEXT_WEEK), today=NEXT_TODAY).score == 3
    assert PulseAnswer.objects.count() == 2


# ── 4. الرفض ───────────────────────────────────────────────────────────


def test_refused_when_flag_is_off(settings):
    school = SchoolFactory()
    user = _staff(school)
    settings.PULSE_ENABLED = False
    with pytest.raises(ValidationError):
        _submit(user, _question(school))


def test_refused_when_key_is_empty(settings):
    school = SchoolFactory()
    user = _staff(school)
    settings.PULSE_FINGERPRINT_KEY = ""
    with pytest.raises(ValidationError):
        _submit(user, _question(school))
    assert PulseAnswer.objects.count() == 0


def test_refused_without_or_after_withdrawn_consent():
    school = SchoolFactory()
    nobody = _staff(school, consent=False)
    with pytest.raises(ValidationError):
        _submit(nobody, _question(school))
    user = _staff(school)
    assert services.withdraw_consent(user) == 1
    with pytest.raises(ValidationError):
        _submit(user, _question(school))
    assert PulseAnswer.objects.count() == 0


def test_refused_for_inactive_other_week_or_other_category_question():
    school = SchoolFactory()
    user = _staff(school)
    for question in (
        _question(school, is_active=False),
        _question(school, week=NEXT_WEEK),
        _question(school, category="support"),
    ):
        with pytest.raises(ValidationError):
            _submit(user, question)
    assert PulseAnswer.objects.count() == 0


@pytest.mark.parametrize("score", [0, 6, -1])
def test_refused_for_score_out_of_range(score):
    school = SchoolFactory()
    user = _staff(school)
    with pytest.raises(ValidationError):
        _submit(user, _question(school), score=score)


def test_database_check_refuses_score_out_of_range():
    school = SchoolFactory()
    question = _question(school)
    with pytest.raises(IntegrityError), transaction.atomic():
        PulseAnswer.objects.create(school=school, question=question, week_start=WEEK, score=9)


def test_refused_for_note_over_200_and_accepted_at_200():
    school = SchoolFactory()
    user = _staff(school)
    with pytest.raises(ValidationError):
        _submit(user, _question(school), note="ا" * 201)
    assert _submit(user, _question(school), note="ا" * 200).note == "ا" * 200


def test_only_one_active_consent_per_user():
    school = SchoolFactory()
    user = _staff(school)
    services.give_consent(user, remind=True, disclosure_version="v2")
    assert PulseConsent.objects.filter(user=user, withdrawn_at__isnull=True).count() == 1
    assert PulseConsent.objects.get(user=user).remind is True


# ── 5. حدُّ الخمسة ─────────────────────────────────────────────────────


def test_small_category_is_hidden_at_storage():
    school = SchoolFactory()
    user = _group(school, MIN_GROUP - 1)
    with pytest.raises(ValidationError):
        _submit(user, _question(school, category="teaching"))
    answer = _submit(user, _question(school))
    assert answer.category == ""


def test_category_of_five_is_stored_with_its_category():
    school = SchoolFactory()
    user = _group(school, MIN_GROUP)
    assert _submit(user, _question(school)).category == "teaching"


# ── 6. البصمة ─────────────────────────────────────────────────────────


def test_fingerprint_is_stable_distinct_and_hides_the_pk():
    school = SchoolFactory()
    a, b = _staff(school), _staff(school)
    first = services.fingerprint_for(a, WEEK)
    assert first == services.fingerprint_for(a, WEEK)
    assert first != services.fingerprint_for(a, NEXT_WEEK)
    assert first != services.fingerprint_for(b, WEEK)
    assert str(a.pk) not in first


# ── 7. الاحتفاظ ────────────────────────────────────────────────────────


def _answer(school, question, week, note="ملاحظة"):
    return PulseAnswer.objects.create(
        school=school, question=question, week_start=week, score=4, note=note
    )


def test_cleanup_clears_notes_after_90_days_and_is_idempotent():
    school = SchoolFactory()
    question = _question(school)
    old = _answer(school, question, TODAY - timedelta(days=90))
    fresh = _answer(school, question, TODAY - timedelta(days=89))
    assert services.cleanup(TODAY) == 1
    assert services.cleanup(TODAY) == 0
    old.refresh_from_db()
    fresh.refresh_from_db()
    assert old.note == ""
    assert fresh.note == "ملاحظة"
    assert old.score == 4


def test_retention_rules_pick_marks_after_90_and_answers_after_730():
    school = SchoolFactory()
    question = _question(school)
    now = timezone.make_aware(datetime(2026, 12, 9, 12, 0))
    for days in (91, 90):
        PulseWeeklyMark.objects.create(
            school=school, week_start=TODAY - timedelta(days=days), fingerprint=f"f{days}"
        )
    _answer(school, question, TODAY - timedelta(days=731))
    _answer(school, question, TODAY - timedelta(days=730))
    rules = {rule.key: rule for rule in RULES}
    marks = rules["pulse.marks"].candidates(now, now)
    answers = rules["pulse.answers"].candidates(now, now)
    assert [m.week_start for m in marks] == [TODAY - timedelta(days=91)]
    assert [a.week_start for a in answers] == [TODAY - timedelta(days=731)]


# ── 8. لا أثرَ في التدقيق ──────────────────────────────────────────────


def test_submit_writes_nothing_to_the_audit_log():
    school = SchoolFactory()
    user = _staff(school)
    before = AuditLog.objects.count()
    answer = _submit(user, _question(school))
    assert AuditLog.objects.count() == before
    assert not AuditLog.objects.filter(object_id=str(answer.pk)).exists()


# ── 9. RLS ────────────────────────────────────────────────────────────


def test_rls_covers_the_four_tables_with_school_isolation():
    migration = importlib.import_module("pulse.migrations.0002_rls")
    assert set(migration.TABLES) == {
        "pulse_pulseconsent",
        "pulse_pulsequestion",
        "pulse_pulseanswer",
        "pulse_pulseweeklymark",
    }
    assert "public.app_rls_school()" in migration.PREDICATE
    if connection.vendor != "postgresql":
        pytest.skip("عقدُ RLS خاصٌّ بـPostgreSQL")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT tablename FROM pg_policies WHERE policyname = 'school_isolation' "
            "AND tablename = ANY(%s)",
            [list(migration.TABLES)],
        )
        assert {row[0] for row in cursor.fetchall()} == set(migration.TABLES)
