"""
tests/test_clinic_audit_every_screen.py — كلُّ شاشةٍ صحّيّةٍ في العيادة تترك سطرَ تدقيق (W-20261020-026).

PDPPL م.11 وم.13: فتحُ قائمة الزيارات ولوحة العيادة والسجلّ الصحّي وصولٌ إلى بياناتٍ صحّيّةٍ
لقاصرين، فيُدقَّق بمعرّفاتٍ فقط. والاختبارُ شموليّ: يبني قائمةَ المسارات من محلّل الروابط، فكلُّ مسارٍ
جديدٍ لا يُصنَّف هنا (صحّيّ أو مستثنًى باسمه وسببه) يُسقطه.
"""

import pytest
from django.core.cache import cache
from django.urls import URLPattern, URLResolver, get_resolver, reverse

from clinic.models import ClinicVisit
from core.models import AuditLog

# شاشاتٌ تعرض بياناً صحّيّاً فرديّاً: اسمُ المسار ← (طريقة بناء الرابط).
HEALTH_VIEWS = {
    "dashboard",
    "health_record",
    "visits_list",
    "quick_entry",
    "quick_queue",
    "referrals",
}

# سطرٌ عند أوّل ظهورِ طالبٍ لا عند كلّ فتح: الذاتيّةُ التحديث (test_health_audit_presence.py)، ومداخلُ
# اختيار الطالب لمن ظهرت عليه علامةُ «يحتاج مراعاةً» (test_health_audit_care_flag.py).
PRESENCE_VIEWS = {
    "quick_incoming",
    "exit_card",
    "quick_search",
    "quick_class",
    "quick_recent",
    "quick_pick",
    "record_visit",
    "record_visit_student",
}

# عددُ الأسطر الجديدة عند أوّل فتحٍ للشاشة (الافتراضُ 1). الإدخالُ السريعُ يكتب سطرَه القائم
# (عدُّ الطابور) ومعه سطرُ ظهورِ طلابه اليوميّ (CLN-03، قرار 2026-11-27)، فسطرانِ لا تغيير في القائم.
EXPECTED_NEW_LINES = {"quick_entry": 2}

# مستثناةٌ مسمّاةٌ بسببها: لا تعرض بياناً صحّيّاً فرديّاً من الطالب.
NON_HEALTH_VIEWS = {
    "needs_care_import": "رفعُ ملفٍّ فقط؛ الصفحةُ لا تعرض سجلّاً، والتقريرُ أعدادٌ",
    "confirm_referral_notice": "كتابةٌ بـPOST تُدقَّق بإشارة post_save على الزيارة ولا تعرض بياناً صحّيّاً",
    "statistics": "أعدادٌ مجمَّعةٌ لا سجلٌّ فرديّ",
    "metrics": "مؤشّراتُ قياس العيادة أعدادٌ وأزمنةٌ مجمَّعةٌ بلا اسمٍ ولا سجلٍّ فرديّ (W-20261020-035)",
    "counts": "لوحةٌ عدديّةٌ بلا أسماءَ وبقمع الخلايا الأقلّ من 5 (W-20261020-031)",
    "api_clinic_charts": "أعدادٌ يوميّةٌ مجمَّعةٌ بصيغة JSON",
    "quick_start": "كتابةٌ بـPOST تُدقَّق بإشارة post_save على الزيارة",
    "quick_service": "كتابةٌ بـPOST برمزٍ معتمدٍ تُدقَّق بإشارة post_save على الزيارة",
    "quick_close": "كتابةٌ بـPOST تُدقَّق بإشارة post_save على الزيارة",
    "quick_receive": "كتابةٌ بـPOST تُدقَّق بإشارة post_save على الزيارة المبدوءة، ووصولُ الخروج يُدقَّق في سجلّ الجناح",
    "referral_close": "كتابةٌ بـPOST تُدقَّق بإشارة post_save على الإحالة",
    "supplies": "قائمةُ مستلزماتٍ (اسمٌ وتاريخٌ وكمّيّة) لا بيانَ شخصيّاً فيها",
    "supply_add": "كتابةٌ بـPOST لصنف مخزونٍ لا بيانَ شخصيّاً فيه",
    "supply_delete": "حذفٌ بـPOST لصنف مخزونٍ لا بيانَ شخصيّاً فيه",
    "visits_export_xlsx": "تصديرُ المعروض في visits_list؛ يُدقَّق بسطر export عبر respond_export بمعرّفاتٍ فقط",
    "visits_export_pdf": "كسابقه PDF",
    "monthly_export_xlsx": "التقريرُ الشهريّ Excel (CLN-09) عددٌ مجمَّعٌ بلا أسماء؛ يُدقَّق بسطر export عبر respond_export",
    "monthly_export_pdf": "كسابقه PDF (CLN-14)",
    "exit_card_excuse": "كتابةٌ بـPOST لوسمٍ بمدّة؛ السببُ لواضعه وحدَه ولا يدخل سجلَّ التدقيق (W-20261119-003)",
    "exit_card_moment": "كتابةٌ بـPOST للحظتَي وصولِ العيادة ومغادرتِها بلا سببٍ ولا بيانٍ صحّيّ (W-20261119-003)",
    "referral_receipt": "إيصالٌ يُدقَّق بسطر export عند كلّ فتحٍ بمعرّفاتٍ فقط",
}


def _clinic_url_names():
    names = set()

    def walk(patterns, ns):
        for p in patterns:
            if isinstance(p, URLResolver):
                walk(p.url_patterns, p.namespace or ns)
            elif isinstance(p, URLPattern) and ns == "clinic" and p.name:
                names.add(p.name)

    walk(get_resolver().url_patterns, None)
    return names


def test_every_clinic_route_is_classified():
    """مسارٌ جديدٌ في العيادة بلا تصنيفٍ (صحّيّ/مستثنًى) يفشل — فيُقرَّر تدقيقُه عمداً."""
    names = _clinic_url_names()
    assert names, "لم تُحلَّ روابط العيادة"
    classified = HEALTH_VIEWS | PRESENCE_VIEWS | set(NON_HEALTH_VIEWS)
    unclassified = names - classified
    assert not unclassified, f"مسارات عيادةٍ بلا تصنيف تدقيق: {sorted(unclassified)}"
    stale = classified - names
    assert not stale, f"تصنيفٌ لمسارات غير موجودة: {sorted(stale)}"


@pytest.mark.django_db
class TestHealthScreensAreAudited:
    def _url(self, name, student):
        if name == "health_record":
            return reverse("clinic:health_record", args=[student.id])
        return reverse(f"clinic:{name}")

    @pytest.mark.parametrize("name", sorted(HEALTH_VIEWS))
    def test_open_leaves_audit_line_without_pii(
        self,
        client_as,
        nurse_user,
        student_user,
        enrolled_student,
        health_record,
        clinic_visit,
        name,
    ):
        client = client_as(nurse_user)
        before = AuditLog.objects.filter(user=nurse_user, action="view").count()

        response = client.get(self._url(name, student_user))
        assert response.status_code == 200

        lines = AuditLog.objects.filter(user=nurse_user, action="view").order_by("-timestamp")
        expected = EXPECTED_NEW_LINES.get(name, 1)
        assert lines.count() == before + expected, f"الشاشة {name} لم تترك سطر تدقيق"
        line = lines.first()
        blob = f"{line.object_repr} {line.object_id} {line.changes}"
        assert student_user.full_name not in blob
        for visit in ClinicVisit.objects.all():
            for text in (visit.reason, visit.treatment):
                if text:
                    assert text not in blob

    @pytest.mark.parametrize("route", ["student_affairs:student_clinic_tab", "clinic-visits"])
    def test_health_routes_outside_the_clinic_are_audited_too(
        self, client_as, principal_user, student_user, enrolled_student, clinic_visit, route
    ):
        """تبويبُ ملفّ الطالب وواجهةُ الزيارات خارج بادئة العيادة، ويلزمهما السطرُ نفسُه (CLN-03)."""
        if route == "clinic-visits":
            url = "/api/v1/clinic/visits/"
        else:
            url = reverse(route, args=[student_user.id])
        lines = AuditLog.objects.filter(
            user=principal_user, action="view", model_name__in=["ClinicVisit", "HealthRecord"]
        )
        before = lines.count()

        assert client_as(principal_user).get(url).status_code == 200

        assert lines.count() == before + 1
        line = lines.order_by("-timestamp").first()
        # فاصلٌ «|» كي لا يطابق «طالب 1» نصَّ «ملف الطالب» متبوعاً بمعرّفٍ يبدأ بـ1
        blob = f"{line.object_repr}|{line.object_id}|{line.changes}"
        assert student_user.full_name not in blob and clinic_visit.reason not in blob

    def test_htmx_partial_is_audited_too(
        self, client_as, nurse_user, student_user, enrolled_student, clinic_visit
    ):
        cache.clear()
        client = client_as(nurse_user)
        before = AuditLog.objects.filter(user=nurse_user, action="view").count()
        response = client.get(reverse("clinic:visits_list"), HTTP_HX_REQUEST="true")
        assert response.status_code == 200
        assert AuditLog.objects.filter(user=nurse_user, action="view").count() == before + 1

    def test_live_search_and_full_open_do_not_repeat_the_same_student(
        self, client_as, nurse_user, student_user, enrolled_student, clinic_visit
    ):
        """الدمجُ بالطالب (قرار 2026-11-27): تكرارُ البحث الحيّ وفتحُ الصفحة لطالبٍ ظهر مرّةً اليومَ لا يكتب سطراً."""
        cache.clear()
        client = client_as(nurse_user)
        before = AuditLog.objects.filter(user=nurse_user, action="view").count()
        for _ in range(5):
            client.get(reverse("clinic:visits_list"), HTTP_HX_REQUEST="true")
        assert AuditLog.objects.filter(user=nurse_user, action="view").count() == before + 1
        client.get(reverse("clinic:visits_list"))
        assert AuditLog.objects.filter(user=nurse_user, action="view").count() == before + 1

    def test_search_term_is_not_logged(
        self, client_as, nurse_user, student_user, enrolled_student, clinic_visit
    ):
        client = client_as(nurse_user)
        client.get(reverse("clinic:visits_list"), {"student": student_user.full_name})
        line = AuditLog.objects.filter(user=nurse_user, action="view").latest("timestamp")
        assert student_user.full_name not in f"{line.object_repr} {line.changes}"
