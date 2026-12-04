"""قدراتُ مجال «الجودة» — قسمٌ من سجلّ القدرات نُقل حرفاً بلا تغيير قدرةٍ ولا حامل (W-20261019-007)."""

from __future__ import annotations

from typing import Any

from core.capabilities.base import Capability, Shared, _cap


def _is_followed_staff(user: Any) -> bool:
    """منحُ قراءةٍ للموظّف المُتابَع **بدوره**: فلا يرثه حاملُ الجناح بالتعيين (متابعةٌ تخصّ صاحبَها)."""
    return str(user.get_role()) in {
        "admin_supervisor",
        "social_worker",
        "psychologist",
        "storekeeper",
        "receptionist",
        "student_affairs_coordinator",
        "it_technician",
        "student_observer",
        "activities_coordinator",
        "librarian",
        "e_projects_coordinator",
        "lab_technician",
        "coordinator",
        "academic_advisor",
    }


def quality_capabilities(shared: Shared) -> list[Capability]:
    from core import permissions as P  # noqa: N812 — اختصارٌ يُقرأ به السجلُّ كجدول

    return [
        # ── الجودة ──────────────────────────────────────────────────
        _cap("quality.access", "وحدةُ الجودة", P.QUALITY_ACCESS),
        _cap("quality.manage", "إدارةُ الخطّة التشغيليّة", P.QUALITY_MANAGE),
        _cap(
            "quality.evaluations",
            "تقييمُ أداء الموظّفين",
            {"principal", "vice_admin", "vice_academic"},
            basis="افتراضُ المنصّة — والنصُّ يجعل الرئيسَ المباشرَ كاتبَ التقييم (م16)",
        ),
        _cap(
            "quality.supervisor_followup",
            "متابعةُ الأداء الإداريّ (إنشاءٌ وتعديل)",
            P.SUPERVISOR_FOLLOWUP_MANAGE,
            basis="قرارُ المالك: استمارة 19 للمدير والنائب الإداريّ (W-20261125-003)",
        ),
        _cap(
            "quality.academic_followup",
            "متابعةُ الأداء الأكاديميّ (إنشاءٌ وتعديل)",
            P.ACADEMIC_FOLLOWUP_MANAGE,
            basis="قرارُ المالك: الأكاديميّةُ للمدير والنائب الأكاديميّ (W-20261128-009)",
        ),
        _cap(
            "quality.leadership_followup",
            "متابعةُ أداء القيادة العليا (إنشاءٌ وتعديل)",
            P.LEADERSHIP_FOLLOWUP_MANAGE,
            basis="قرارُ المالك: استمارتا النائبين للمدير وحدَه (W-20261203-001)",
        ),
        _cap(
            "quality.followup_manage",
            "بوّابةُ إدارة المتابعات (ثمّ تُقصر على قسم الاستمارة)",
            P.SUPERVISOR_FOLLOWUP_MANAGE | P.ACADEMIC_FOLLOWUP_MANAGE,
            basis="W-20261128-009: حارسُ شاشات الإنشاء والتعديل والإرسال والحذف",
        ),
        _cap(
            "quality.school_plans_manage",
            "الخططُ المدرسية: لوحتُها وإسنادُها واعتمادُها (ثمّ تُقصر على قسم الناظر)",
            P.SCHOOL_PLANS_MANAGE,
            basis="قرارُ المالك: المديرُ الكلّ، وكلُّ نائبٍ خططَ قسمه (W-20261204-004)",
        ),
        _cap(
            "quality.ministry_followups_manage",
            "متابعاتُ الوزارة: لوحتُها وتسجيلُها وتوصياتُها (ثمّ تُقصر على قسم الناظر)",
            P.MINISTRY_FOLLOWUPS_MANAGE,
            basis="قرارُ المالك: المديرُ الكلّ، وكلُّ نائبٍ جهاتِ قسمه (W-20261204-005)",
        ),
        _cap(
            "quality.supervisor_followup_view",
            "قراءةُ متابعات الأداء الإداريّ والأكاديميّ",
            P.SUPERVISOR_FOLLOWUP_MANAGE | P.ACADEMIC_FOLLOWUP_MANAGE,
            scope="الموظّفُ المُتابَع يقرأ متابعاته المحفوظة وحدَها",
            basis="قرارُ المالك: استمارة 19 (W-20261125-003)",
            grant=_is_followed_staff,
        ),
        _cap("observation.create", "الزيارةُ الإشرافيّة", P.OBSERVATION_CREATE),
        _cap("observation.self", "التقييمُ الذاتيّ", P.OBSERVATION_SELF_CREATE),
        _cap("observation.peer", "تبادلُ الزيارات", P.OBSERVATION_PEER_CREATE),
    ]
