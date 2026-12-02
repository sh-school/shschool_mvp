"""تاريخُ ميلاد الطالب القاصر مشفَّرٌ at-rest (PDPPL م.16) — N-076 تقليص (1 من 2).

`Profile.birth_date` غادر الكود وحالةَ Django والعمودُ باقٍ في القاعدة؛ `date_of_birth`
يقرأ المشفَّرَ وحده ويكتبه، وحارسةُ الهجرة 0091 توقف النشر إن خالف المشفَّرُ القديم.
"""

from datetime import date

import pytest
from django.db import connection

from core.models import Profile

from .conftest import UserFactory

DOB = date(2011, 5, 17)


def _raw(profile, column):
    with connection.cursor() as cur:
        cur.execute(f"SELECT {column} FROM core_profile WHERE id = %s", [profile.pk])
        return cur.fetchone()[0]


def _profile_with_dob():
    profile = Profile.objects.create(user=UserFactory())
    profile.date_of_birth = DOB
    profile.save()
    return profile


@pytest.mark.django_db
class TestBirthDateEncrypted:
    def test_stored_value_is_not_a_plain_date(self):
        profile = _profile_with_dob()

        raw = _raw(profile, "birth_date_encrypted")

        assert raw, "العمودُ المشفَّر فارغ"
        assert "2011" not in raw and "05-17" not in raw, "القيمةُ في القاعدة تاريخٌ صريح"

    def test_reads_back_as_a_date(self):
        profile = _profile_with_dob()

        assert Profile.objects.get(pk=profile.pk).date_of_birth == DOB

    def test_model_no_longer_has_the_plain_field(self):
        assert "birth_date" not in {f.name for f in Profile._meta.get_fields()}

    def test_update_fields_with_date_of_birth_maps_to_encrypted(self):
        profile = _profile_with_dob()
        profile.date_of_birth = date(2012, 1, 2)
        profile.save(update_fields=["date_of_birth"])

        assert Profile.objects.get(pk=profile.pk).date_of_birth == date(2012, 1, 2)

    def test_clearing_clears_the_encrypted_column(self):
        profile = _profile_with_dob()
        profile.date_of_birth = None  # التفريغُ فعلٌ صريح؛ حفظٌ عاديّ لا يصفّر
        profile.save()

        assert _raw(profile, "birth_date_encrypted") in ("", None)
        assert Profile.objects.get(pk=profile.pk).date_of_birth is None

    def test_corrupt_value_reads_none_and_logs_pk_not_value(self, caplog):
        profile = _profile_with_dob()
        Profile.objects.filter(pk=profile.pk).update(birth_date_encrypted="not-a-date")

        with caplog.at_level("WARNING"):
            value = Profile.objects.get(pk=profile.pk).date_of_birth

        assert value is None
        assert str(profile.pk) in caplog.text
        assert "not-a-date" not in caplog.text and "2011" not in caplog.text


@pytest.mark.django_db
def test_birth_date_column_dropped_from_database():
    """N-076 (2 من 2): بعد الهجرات لا عمود birth_date في الجدول والمشفَّر قائم."""
    with connection.cursor() as cur:
        description = connection.introspection.get_table_description(cur, Profile._meta.db_table)
    columns = {col.name for col in description}

    assert "birth_date" not in columns
    assert "birth_date_encrypted" in columns


def test_no_write_bypasses_profile_save():
    """حارسٌ معماريّ: لا `.update(birth_date…)` ولا `bulk_*` على Profile خارج save().

    وإلّا بقي المشفَّرُ قديماً وتقدّم على الصريح الصحيح (حكم 0105 M1).
    """
    import ast
    import pathlib

    root = pathlib.Path(__file__).resolve().parent.parent
    skipped = {"tests", "migrations", "scripts", "node_modules", "worktrees", "staticfiles"}
    offenders = []
    for path in root.rglob("*.py"):
        rel = path.relative_to(root)
        if skipped & set(rel.parts) or any(p.startswith(".") for p in rel.parts):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            attr = node.func.attr
            if attr == "update" and any(
                k.arg in {"birth_date", "birth_date_encrypted"} for k in node.keywords
            ):
                offenders.append(f"{rel}:{node.lineno}")
            elif attr in {"bulk_create", "bulk_update"} and any(
                isinstance(n, ast.Name) and n.id == "Profile" for n in ast.walk(node.func)
            ):
                offenders.append(f"{rel}:{node.lineno}")

    assert offenders == [], f"كتابةٌ على Profile تتجاوز save(): {offenders}"


@pytest.mark.django_db
def test_admin_inline_does_not_expose_plain_birth_date():
    from core.admin import ProfileInline

    assert "birth_date" not in ProfileInline.fields
    assert "date_of_birth" in ProfileInline.readonly_fields


# ── W-20261002-041: لا فقدانَ لتاريخ قاصر عند تحويل الكتّاب إلى date_of_birth ──


@pytest.mark.django_db
class TestNoLossOnDobWriters:
    def _profile(self):
        return Profile.objects.get(pk=_profile_with_dob().pk)

    def test_setter_writes_the_encrypted_column(self):
        p = self._profile()
        assert "2011" not in _raw(p, "birth_date_encrypted")
        assert p.date_of_birth == DOB

    def test_update_fields_save_without_the_date_keeps_it(self):
        p = self._profile()
        p.notes = "ملاحظة"
        p.save(update_fields=["notes"])
        assert Profile.objects.get(pk=p.pk).date_of_birth == DOB

    def test_plain_save_of_a_stale_object_never_zeroes(self):
        """حفظٌ عاديّ لكائنٍ قُرئ مفرَّغَ المشفَّر في الذاكرة لا يمسح تاريخَ قاصر."""
        p = self._profile()
        stale = Profile.objects.get(pk=p.pk)
        stale.birth_date_encrypted = ""
        stale.notes = "x"
        stale.save()
        assert Profile.objects.get(pk=p.pk).date_of_birth == DOB

    def test_save_from_an_object_read_before_the_encrypted_value_was_set(self):
        stale = Profile.objects.create(user=UserFactory())  # لا تاريخ بعد
        other = Profile.objects.get(pk=stale.pk)
        other.date_of_birth = DOB
        other.save()
        stale.notes = "لا يمسّ التاريخ"
        stale.save()
        assert Profile.objects.get(pk=stale.pk).date_of_birth == DOB

    def test_explicit_change_through_the_setter(self):
        p = self._profile()
        p.date_of_birth = date(2012, 3, 4)
        p.save(update_fields=["birth_date_encrypted"])
        assert Profile.objects.get(pk=p.pk).date_of_birth == date(2012, 3, 4)

    def test_ministry_import_creates_and_updates(self):
        from core.ministry_import import _sync_student_profile

        student, cache = UserFactory(), {}
        _sync_student_profile(student, DOB, cache)
        assert Profile.objects.get(user=student).date_of_birth == DOB
        _sync_student_profile(student, date(2012, 1, 2), cache)
        assert Profile.objects.get(user=student).date_of_birth == date(2012, 1, 2)

    def test_ministry_import_unchanged_date_leaves_encrypted_alone(self):
        from core.ministry_import import _sync_student_profile

        student = UserFactory()
        cache = {}
        _sync_student_profile(student, DOB, cache)
        before = _raw(Profile.objects.get(user=student), "birth_date_encrypted")
        _sync_student_profile(student, DOB, cache)
        assert _raw(Profile.objects.get(user=student), "birth_date_encrypted") == before

    def test_student_update_service_sets_changes_and_clears_explicitly(self):
        from types import SimpleNamespace

        from student_affairs.services import StudentService

        student, school = UserFactory(), SimpleNamespace(code="T")
        data = {"full_name": "اسم", "birth_date": DOB, "notes": "n"}
        StudentService.update_student(student, school, data)
        assert Profile.objects.get(user=student).date_of_birth == DOB
        StudentService.update_student(student, school, {**data, "birth_date": date(2012, 5, 6)})
        assert Profile.objects.get(user=student).date_of_birth == date(2012, 5, 6)
        StudentService.update_student(
            student, school, {"full_name": "اسم", "notes": "m"}
        )  # غيابُ المفتاح لا يفرّغ
        assert Profile.objects.get(user=student).date_of_birth == date(2012, 5, 6)
        StudentService.update_student(
            student, school, {**data, "birth_date": None}
        )  # تفريغٌ من النموذج
        assert Profile.objects.get(user=student).date_of_birth is None


def test_no_direct_birth_date_write_outside_profile():
    """حارسٌ نصّيّ: لا `profile.birth_date` ولا `Profile(... birth_date=)` خارج Profile والهجرات."""
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parent.parent
    allowed = {"core/models/user.py"}
    skipped = {"tests", "migrations", "scripts", "node_modules", "worktrees", "staticfiles", "docs"}
    pat = re.compile(r"\.birth_date\b|Profile[^\n]*\bbirth_date\s*=")
    offenders = []
    for path in root.rglob("*.py"):
        rel = path.relative_to(root)
        if skipped & set(rel.parts) or any(part.startswith(".") for part in rel.parts):
            continue
        if rel.as_posix() in allowed:
            continue
        for no, line in enumerate(
            path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1
        ):
            if pat.search(line.split("#", 1)[0]):
                offenders.append(f"{rel}:{no}")
    assert (
        offenders == []
    ), f"كتابةٌ أو قراءةٌ لـbirth_date خارج Profile — استعمل date_of_birth: {offenders}"
