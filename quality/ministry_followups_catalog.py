"""القائمةُ الثابتةُ لـ«متابعات الوزارة»: الجهاتُ العشرُ وموادُّ التوجيه التربويّ (W-20261204-005).

قائمةُ الوزارة كما وردت وبترتيبها، فلا تُشتقّ من جدول الموادّ في المنصّة.
"""

from __future__ import annotations

from dataclasses import dataclass

ACADEMIC = "academic"
ADMINISTRATIVE = "administrative"

SUPERVISION_CODE = "educational_supervision"


@dataclass(frozen=True)
class Entity:
    code: str
    title: str
    section: str


ENTITIES: tuple[Entity, ...] = (
    Entity("school_admin_support", "قسم دعم الإدارة المدرسية", ADMINISTRATIVE),
    Entity(SUPERVISION_CODE, "إدارة التوجيه التربوي", ACADEMIC),
    Entity("e_learning", "إدارة التعليم الإلكتروني", ACADEMIC),
    Entity("special_education", "إدارة التربية الخاصة", ACADEMIC),
    Entity("health_safety", "إدارة الصحة والسلامة", ADMINISTRATIVE),
    Entity("early_education", "إدارة التعليم المبكر", ACADEMIC),
    Entity("activities", "قسم الأنشطة", ACADEMIC),
    Entity("student_protection", "قسم حماية ورعاية الطالب", ADMINISTRATIVE),
    Entity("learning_resources", "قسم مصادر التعلم", ACADEMIC),
    Entity("information_systems", "قسم نظم المعلومات", ADMINISTRATIVE),
)

SUBJECTS: tuple[tuple[str, str], ...] = (
    ("islamic", "التربية الإسلامية"),
    ("arabic", "اللغة العربية"),
    ("english", "اللغة الإنجليزية"),
    ("math", "الرياضيات"),
    ("prep_science", "العلوم الإعدادي"),
    ("physics", "الفيزياء"),
    ("biology", "الأحياء"),
    ("chemistry", "الكيمياء"),
    ("social_studies", "الدراسات الاجتماعية"),
    ("computing_it", "الحوسبة وتكنولوجيا المعلومات"),
    ("visual_arts", "الفنون البصرية"),
    ("physical_education", "التربية البدنية"),
)

BY_CODE: dict[str, Entity] = {entity.code: entity for entity in ENTITIES}
ENTITY_CHOICES: list[tuple[str, str]] = [(e.code, e.title) for e in ENTITIES]
SUBJECT_TITLES: dict[str, str] = dict(SUBJECTS)
