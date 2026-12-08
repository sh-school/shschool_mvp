"""فئاتُ سؤال الأسبوع الوظيفيّة — جدولٌ صريحٌ لا قاعدة (قرار المالك D-29 و2026-12-08).

كلُّ دورٍ في `Role.ROLES` إمّا مستثنًى أو في فئةٍ واحدةٍ بالضبط؛ وحارسُ ذلك في
`tests/test_pulse_foundation.py`، فدورٌ جديدٌ يُضاف إلى المنصّة بلا حكمٍ هنا يكسر الاختبار.
"""

from __future__ import annotations

from typing import Any

TEACHING = "teaching"
LEADERSHIP = "leadership"
SUPERVISION = "supervision"
SUPPORT = "support"

CATEGORIES: tuple[str, ...] = (TEACHING, LEADERSHIP, SUPERVISION, SUPPORT)

CATEGORY_LABELS: dict[str, str] = {
    TEACHING: "تدريس",
    LEADERSHIP: "قيادة وتنسيق",
    SUPERVISION: "إشراف",
    SUPPORT: "دعم وخدمات",
}

#: أدوارٌ لا تصلها الميزة أصلاً: المستفيدون والنظام وفنّيّ التقنية.
EXCLUDED_ROLES: frozenset[str] = frozenset(
    {"student", "parent", "platform_developer", "it_technician"}
)

ROLE_CATEGORY: dict[str, str] = {
    **dict.fromkeys(
        ("teacher", "ese_teacher", "teacher_assistant", "ese_assistant"),
        TEACHING,
    ),
    **dict.fromkeys(
        (
            "principal",
            "vice_admin",
            "vice_academic",
            "coordinator",
            "activities_coordinator",
            "e_projects_coordinator",
            "student_affairs_coordinator",
        ),
        LEADERSHIP,
    ),
    **dict.fromkeys(("admin_supervisor", "bus_supervisor", "student_observer"), SUPERVISION),
    **dict.fromkeys(
        (
            "social_worker",
            "psychologist",
            "academic_advisor",
            "speech_therapist",
            "occupational_therapist",
            "support_companion",
            "nurse",
            "librarian",
            "transport_officer",
            "admin",
            "secretary",
            "receptionist",
            "lab_technician",
            "storekeeper",
            "accountant",
            "canteen_supervisor",
            "services_worker",
            "messenger",
            "specialist",
        ),
        SUPPORT,
    ),
}

#: أصغرُ حجمٍ لفئةٍ يُخزَّن جوابُ أفرادها باسم فئتهم؛ ما دونه يُخزَّن بلا فئة.
MIN_GROUP = 5


def category_for(user: Any) -> str | None:
    """فئةُ المستخدم من دوره الحاليّ؛ `None` للمستثنى أو من بلا دور."""
    role = getattr(user, "role", None)
    if not role or role in EXCLUDED_ROLES:
        return None
    return ROLE_CATEGORY.get(role)


def category_size(school: Any, category: str) -> int:
    """عددُ المستخدمين النشطين في المدرسة بأدوار الفئة (كلُّ مستخدمٍ مرّةً واحدة)."""
    from core.models import Membership

    roles = [name for name, cat in ROLE_CATEGORY.items() if cat == category]
    return (
        Membership.objects.filter(
            school=school, is_active=True, user__is_active=True, role__name__in=roles
        )
        .values("user_id")
        .distinct()
        .count()
    )
