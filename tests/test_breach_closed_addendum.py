"""
tests/test_breach_closed_addendum.py
W-20261208-003: ملحقُ تقييمٍ بعد إغلاق الخرق — قرارا إشعار NCSA وإخطار الأفراد وسببُهما بلا تعديل الخرق.

لا أسماءَ حقيقيّة ولا أرقامَ هويّة: بياناتٌ اصطناعيّة فقط.
"""

from datetime import UTC, datetime

import pytest
from django.core.exceptions import PermissionDenied
from django.forms.models import model_to_dict
from django.template.loader import render_to_string

from breach import selectors, services
from breach.services import InvalidTransitionError
from core.models import AuditLog, BreachReport
from tests.conftest import MembershipFactory, RoleFactory, UserFactory

REASON_A = "لم يثبت وصولٌ إلى بيانات الطلاب خارج المدرسة"
REASON_B = "لا ضررَ جسيمَ على الأفراد بحسب نتيجة التحقيق"


def _make(school, user, status):
    return BreachReport.objects.create(
        school=school,
        title="خرقٌ اصطناعيّ للاختبار",
        description="وصف",
        discovered_at=datetime(2026, 11, 1, 8, 0, tzinfo=UTC),
        affected_count=5,
        immediate_action="عزل النظام",
        containment_action="تغيير كلمات المرور",
        notification_text="نصّ إشعارٍ اصطناعي",
        individuals_status="not_required",
        individuals_assessment_note="لا ضرر جسيم (اختبار)",
        reported_by=user,
        status=status,
    )


@pytest.fixture
def closed(db, school, principal_user):
    return _make(school, principal_user, "resolved")


def _add(breach, user, **over):
    args = {
        "ncsa_notified": False,
        "ncsa_reason": REASON_A,
        "individuals_required": False,
        "individuals_reason": REASON_B,
        "user": user,
    }
    args.update(over)
    return services.add_closed_addendum(breach, **args)


def _rows(breach):
    return AuditLog.objects.filter(object_id=str(breach.pk), changes__has_key="addendum")


def _post(c, breach, **over):
    data = {
        "ncsa_notified": "0",
        "ncsa_reason": REASON_A,
        "individuals_required": "0",
        "individuals_reason": REASON_B,
    }
    data.update(over)
    return c.post(f"/breach/{breach.pk}/addendum/", data)


@pytest.mark.django_db
class TestAddendumService:
    def test_adds_one_audit_row_and_leaves_the_breach_untouched(self, closed, principal_user):
        before = model_to_dict(closed)
        _add(closed, principal_user, affected_count=7, containment_update="عُزل الحساب")
        closed.refresh_from_db()
        assert model_to_dict(closed) == before
        rows = list(_rows(closed))
        assert len(rows) == 1
        data = rows[0].changes["addendum"]
        assert data["ncsa_notified"] is False and data["individuals_required"] is False
        assert data["affected_count_corrected"] == 7
        assert data["containment_update"] == "عُزل الحساب"
        assert rows[0].user_id == principal_user.pk

    @pytest.mark.parametrize("status", ["discovered", "assessing", "notified"])
    def test_refused_on_a_breach_that_is_not_closed(self, school, principal_user, status):
        breach = _make(school, principal_user, status)
        with pytest.raises(InvalidTransitionError):
            _add(breach, principal_user)
        assert not _rows(breach).exists()

    @pytest.mark.parametrize(
        "over",
        [
            {"ncsa_reason": ""},
            {"ncsa_reason": "   قصير   "},
            {"individuals_reason": "قصير"},
            {"ncsa_reason": "س" * 2001},
            {"individuals_reason": "س" * 2001},
            {"containment_update": "س" * 2001},
        ],
    )
    def test_short_empty_or_oversized_text_is_rejected(self, closed, principal_user, over):
        with pytest.raises(InvalidTransitionError):
            _add(closed, principal_user, **over)
        assert not _rows(closed).exists()

    def test_two_addenda_stay_and_are_listed_newest_first(self, closed, principal_user):
        _add(closed, principal_user, ncsa_reason="السبب الأوّل للقرار الأوّل هنا")
        first = _rows(closed).get()
        _add(closed, principal_user, ncsa_reason="السبب الثاني للقرار الثاني هنا")
        first.refresh_from_db()
        assert first.changes["addendum"]["ncsa_reason"] == "السبب الأوّل للقرار الأوّل هنا"
        listed = selectors.addenda_for(closed)
        assert [a["ncsa_reason"] for a in listed] == [
            "السبب الثاني للقرار الثاني هنا",
            "السبب الأوّل للقرار الأوّل هنا",
        ]
        assert any(h["what"] == "ملحق تقييم بعد الإغلاق" for h in selectors.history_for(closed))

    def test_the_addendum_row_cannot_be_updated_or_deleted(self, closed, principal_user):
        _add(closed, principal_user)
        row = _rows(closed).get()
        row.changes = {"addendum": {}}
        with pytest.raises(PermissionDenied):
            row.save()
        with pytest.raises(PermissionDenied):
            row.delete()
        with pytest.raises(PermissionDenied):
            _rows(closed).delete()
        with pytest.raises(PermissionDenied):
            _rows(closed).update(object_repr="x")


@pytest.mark.django_db
class TestAddendumViews:
    def test_without_the_capability_it_is_403_and_nothing_is_written(
        self, client_as, school, closed
    ):
        user = UserFactory(full_name="معلّم اصطناعي")
        MembershipFactory(user=user, school=school, role=RoleFactory(school=school, name="teacher"))
        assert _post(client_as(user), closed).status_code == 403
        assert not _rows(closed).exists()

    def test_get_is_405_and_post_by_the_owner_adds_the_addendum(
        self, client_as, principal_user, closed
    ):
        c = client_as(principal_user)
        assert c.get(f"/breach/{closed.pk}/addendum/").status_code == 405
        assert _post(c, closed, affected_count="9").status_code == 302
        assert _rows(closed).count() == 1

    def test_invalid_post_is_refused_without_a_row(self, client_as, principal_user, closed):
        _post(client_as(principal_user), closed, ncsa_reason="قصير")
        assert not _rows(closed).exists()

    def test_detail_shows_the_addendum_and_the_form_only_when_closed(
        self, client_as, principal_user, school, closed
    ):
        c = client_as(principal_user)
        _post(c, closed, affected_count="9")
        html = c.get(f"/breach/{closed.pk}/").content.decode()
        assert principal_user.full_name in html
        assert REASON_A in html and "مصحَّح بالملحق" in html
        assert f"/breach/{closed.pk}/addendum/" in html
        open_breach = _make(school, principal_user, "assessing")
        open_html = c.get(f"/breach/{open_breach.pk}/").content.decode()
        assert "/addendum/" not in open_html

    def test_pdf_template_carries_the_addendum_section(self, closed, principal_user):
        _add(closed, principal_user, affected_count=9)
        html = render_to_string(
            "breach/pdf_report.html",
            {
                "breach": closed,
                "addenda": selectors.addenda_for(closed),
                "generated_by": principal_user,
            },
        )
        assert "ملحق التقييم بعد الإغلاق" in html and REASON_B in html
