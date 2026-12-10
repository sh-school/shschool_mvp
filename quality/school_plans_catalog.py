"""القائمةُ الثابتةُ لخطط المدرسة (W-20261204-004) — بترتيب المالك وأسمائه.

المصدرُ قائمةُ أسماءٍ فقط؛ محتوى الخطة لا يُبنى داخل المنصّة. خططُ الأقسام الأكاديمية
رمزٌ واحدٌ (`department`) بصفٍّ لكلّ قسمٍ نشط.
"""

from __future__ import annotations

from dataclasses import dataclass

ACADEMIC = "academic"
ADMINISTRATIVE = "administrative"
DEPARTMENT_CODE = "department"
DEPARTMENT_TITLE = "خطط الأقسام الأكاديمية"

SECTION_TITLES: dict[str, str] = {
    ACADEMIC: "الخطط الأكاديمية",
    ADMINISTRATIVE: "الخطط الإدارية",
}

#: خطتا النائبين: يعتمدهما المديرُ وحدَه. المفتاحُ رمزُ الخطة والقيمةُ دورُ صاحبها.
VICE_PLAN_ROLES: dict[str, str] = {
    "vice_academic": "vice_academic",
    "vice_admin": "vice_admin",
}


@dataclass(frozen=True)
class PlanKind:
    code: str
    title: str
    section: str


_ACADEMIC = (
    ("vice_academic", "خطة النائب الأكاديمي"),
    ("academic_achievement", "خطة التحصيل الأكاديمي"),
    ("educational_programs", "خطة البرامج التعليمية"),
    ("professional_development", "خطة التطوير المهني"),
    ("international_tests", "خطة الاختبارات الدولية"),
    ("learning_resources", "خطة مصادر التعلم"),
    ("academic_guidance", "خطة الإرشاد الأكاديمي"),
    ("e_learning", "خطة التعليم الإلكتروني"),
    ("scientific_research", "خطة البحث العلمي"),
    ("high_achievers", "خطة الطلاب الفائقين"),
    ("gifted", "خطة الطلاب الموهوبين"),
    ("extracurricular", "خطة الأنشطة اللاصفية"),
    (DEPARTMENT_CODE, DEPARTMENT_TITLE),
)

_ADMINISTRATIVE = (
    ("vice_admin", "خطة النائب الإداري"),
    ("student_affairs_coordinator", "خطة منسق شؤون الطلاب"),
    ("student_affairs", "خطة شؤون الطلاب"),
    ("social_worker", "خطة الأخصائي الاجتماعي"),
    ("psychologist", "خطة الأخصائي النفسي"),
    ("canteen_supervisor", "خطة مشرف المقصف"),
    ("storekeeper", "خطة أمين المخزن"),
)

PLAN_KINDS: tuple[PlanKind, ...] = tuple(
    [PlanKind(code, title, ACADEMIC) for code, title in _ACADEMIC]
    + [PlanKind(code, title, ADMINISTRATIVE) for code, title in _ADMINISTRATIVE]
)

BY_CODE: dict[str, PlanKind] = {kind.code: kind for kind in PLAN_KINDS}
ORDER: dict[str, int] = {kind.code: index for index, kind in enumerate(PLAN_KINDS)}
#: الخططُ المفردة (19) — كلُّ ما عدا خطط الأقسام.
SINGLE_CODES: tuple[str, ...] = tuple(k.code for k in PLAN_KINDS if k.code != DEPARTMENT_CODE)
CODE_CHOICES: list[tuple[str, str]] = [(k.code, k.title) for k in PLAN_KINDS]

#: خططُ تجربة «إجراءات الخطة» (W-20261210-001): ما خارجها يعطي 404 ولا يُعرض له جدول.
PLAN_CONTENT_PILOT_CODES: tuple[str, ...] = ("academic_achievement",)


def is_content_pilot(code: str) -> bool:
    """أخطةُ هذا الرمز ضمن بوّابة تجربة الإجراءات؟"""
    return code in PLAN_CONTENT_PILOT_CODES
