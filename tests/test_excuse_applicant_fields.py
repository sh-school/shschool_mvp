"""حقولُ مقدّم الطلب في نموذج منح العذر (N-145): اختياريّةٌ، تُحفظ عبر `grant_excuse`، والهاتفُ لا يخرج إلى السجلّات.

- منحٌ بالحقول الثلاثة يحفظها، والهاتفُ مشفَّرٌ في القاعدة، ويظهر على بطاقة العذر لمن منح.
- منحٌ بلا الحقول ينجح كما كان.
- الهاتفُ لا يُكتب في السجلّات ولا في سجلّ المراجعة ولا في رسالة الخطأ.
"""

import logging

import pytest
from django.db import connection
from django.urls import reverse

from core.models import AuditLog
from operations.excuses import ExcuseError, check_applicant_input
from operations.models import AbsenceExcuse
from tests.test_absence_excuses import _absent_day, _report  # noqa: F401
from tests.test_period_register import (  # noqa: F401 — التجهيزاتُ نفسُها
    SUNDAY,
    kids,
    klass,
    subjects,
    supervisor,
    teacher,
    year,
)

# الساعةُ مثبَّتةٌ: الطلبُ يُقارَن بمهلة الغياب، فلا يتغيّر مسارُ الحفظ مع يوم التشغيل.
pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

PHONE = "+97455000001"
LONG_PHONE = PHONE + "0" * 9  # 21 خانةً: أطولُ من حقل النموذج (20)


def _grant_url(klass, kid):
    return reverse("wings:excuse_grant", args=[klass.id, kid.id])


def _form(**extra):
    data = {
        "date_from": SUNDAY.isoformat(),
        "date_to": SUNDAY.isoformat(),
        "kind": "medical",
        "document": _report(),
    }
    data.update(extra)
    return data


class TestTheFieldsAreSaved:
    def test_the_three_fields_are_saved_and_the_phone_is_encrypted(
        self, client_as, school, seeded_calendar, klass, kids, teacher, supervisor
    ):
        _absent_day(school, klass, kids[0], teacher, supervisor)
        client = client_as(supervisor)

        response = client.post(
            _grant_url(klass, kids[0]),
            _form(
                applicant_name="ولي أمر الطالب", applicant_relation="الأب", applicant_phone=PHONE
            ),
        )

        assert response.status_code == 302
        excuse = AbsenceExcuse.objects.get(student=kids[0])
        assert excuse.applicant_name == "ولي أمر الطالب"
        assert excuse.applicant_relation == "الأب"
        assert excuse.applicant_phone == PHONE
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT applicant_phone FROM operations_absenceexcuse WHERE id = %s", [excuse.pk]
            )
            (stored,) = cursor.fetchone()
        assert PHONE not in stored, "الهاتفُ مشفَّرٌ في القاعدة لا نصّاً خامّاً"

        page = client.get(
            reverse("wings:student_events", args=[klass.id, kids[0].id])
        ).content.decode()
        assert "ولي أمر الطالب" in page and "الأب" in page
        assert PHONE in page, "البطاقةُ تُظهر الهاتفَ لمن منح العذر"

    def test_a_grant_without_the_fields_still_succeeds(
        self, client_as, school, seeded_calendar, klass, kids, teacher, supervisor
    ):
        _absent_day(school, klass, kids[0], teacher, supervisor)

        response = client_as(supervisor).post(_grant_url(klass, kids[0]), _form())

        assert response.status_code == 302
        excuse = AbsenceExcuse.objects.get(student=kids[0])
        assert excuse.applicant_name == "" and excuse.applicant_relation == ""
        assert excuse.applicant_phone == ""


class TestThePhoneStaysOutOfLogs:
    def test_the_phone_is_not_logged_nor_audited(
        self, client_as, school, seeded_calendar, klass, kids, teacher, supervisor, caplog
    ):
        _absent_day(school, klass, kids[0], teacher, supervisor)
        caplog.set_level(logging.DEBUG)

        client_as(supervisor).post(
            _grant_url(klass, kids[0]),
            _form(applicant_name="ولي", applicant_relation="الأب", applicant_phone=PHONE),
        )

        assert PHONE not in caplog.text, "الهاتفُ لا يُكتب في السجلّات"
        audit = AuditLog.objects.filter(object_repr__startswith="عذرُ غياب")
        assert audit.exists()
        for log in audit:
            assert PHONE not in str(log.changes), "سجلُّ المراجعة يحمل الصلةَ والإقرار وحدَهما"

    def test_an_overlong_phone_is_refused_without_being_echoed(
        self, client_as, school, seeded_calendar, klass, kids, teacher, supervisor, caplog
    ):
        _absent_day(school, klass, kids[0], teacher, supervisor)
        caplog.set_level(logging.DEBUG)
        client = client_as(supervisor)

        response = client.post(
            _grant_url(klass, kids[0]),
            _form(applicant_name="ولي", applicant_phone=LONG_PHONE),
            follow=True,
        )

        assert not AbsenceExcuse.objects.exists()
        assert "أطولُ من المسموح" in response.content.decode()
        assert LONG_PHONE not in response.content.decode(), "رسالةُ الخطأ لا تردّ الهاتف"
        assert LONG_PHONE not in caplog.text


class TestTheValidation:
    def test_a_phone_without_digits_is_refused(self):
        with pytest.raises(ExcuseError, match="غيرُ صالح"):
            check_applicant_input(applicant_name="", applicant_relation="", applicant_phone="abc")

    def test_an_overlong_name_is_refused_not_cut(self):
        with pytest.raises(ExcuseError, match="اسمُ مقدّم الطلب أطولُ"):
            check_applicant_input(
                applicant_name="س" * 151, applicant_relation="", applicant_phone=""
            )

    def test_the_empty_fields_pass(self):
        check_applicant_input(applicant_name="", applicant_relation="", applicant_phone="")
