"""بذرُ التدريس لمدرسة المعاينة: موادّ وإسنادُ معلّمين وقسمُ منسّق وصلاحيةُ التقرير الشهري للمدير (W-20261130-001).

لا يعمل إلّا في بيئة المعاينة، ولا يلمس إلّا حسابات المعاينة الموسومة (الاسمُ يبدأ بـ«[وهميّ») داخل المدرسة المعطاة.
متساوي الأثر: إضافةٌ فقط — لا حذفَ ولا نقلَ إسنادٍ قائمٍ ولا مسَّ معلّمٍ حقيقيّ.

يستدعيه البذرُ الكامل لمدرسة المعاينة الثانية (`--with-department`) وأمرُ `preview_accounts --sync` للمدرسة الأولى.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db.models import QuerySet

from core import capability_grants
from core.academic_calendar import academic_year_for_school
from core.models import ClassGroup, CustomUser, Department, Membership, School
from core.preview_accounts import FULL_NAME_PREFIX, NAME_PREFIX, in_preview_environment
from operations.models import Subject, SubjectClassAssignment

#: موادّ المعاينة الوهميّة: (الاسم، طبيعتها تربويّاً) — ثلاثٌ تكفي لمادّتين لكلّ شعبة.
SUBJECTS: tuple[tuple[str, str], ...] = (
    ("الرياضيات", "heavy"),
    ("العلوم", "heavy"),
    ("اللغة العربية", "regular"),
)
#: خطّةُ الإسناد: (الدور، فهارسُ الشعب من أوّل شُعب العام، المواد). لكلّ معلّمٍ شعبتان، ولكلّ شعبةٍ مادّتان.
TEACHING_PLAN: tuple[tuple[str, tuple[int, int], tuple[str, str]], ...] = (
    ("teacher", (0, 1), ("الرياضيات", "العلوم")),
    ("ese_teacher", (2, 3), ("اللغة العربية", "الرياضيات")),
)
#: عددُ الشعب التي تُنظر في الخطّة (أوّل أربع شعب بترتيب الصفّ والشعبة).
CLASSES_CONSIDERED = 4
WEEKLY_PERIODS = 2
CAPABILITY = "monthly_report.manage"
DEPARTMENT_CODE = "preview_math"
DEPARTMENT_NAME = f"{FULL_NAME_PREFIX}الرياضيات"
GRANT_REASON = "تكليف التقرير الشهري في بذر المعاينة (حسابٌ وهميّ)"


def _preview_person(school: School, role: str) -> CustomUser | None:
    """حسابُ الدور الموسوم في المدرسة — الوسمُ الاسميّ يحجب أيَّ حسابٍ غير وهميّ."""
    membership = (
        Membership.objects.filter(
            school=school,
            role__name=role,
            is_active=True,
            user__is_active=True,
            user__full_name__startswith=NAME_PREFIX,
        )
        .select_related("user")
        .order_by("user__full_name", "pk")
        .first()
    )
    return membership.user if membership is not None else None


def _seed_subjects(school: School) -> dict[str, Subject]:
    """يُنشئ المواد الوهميّة الناقصة ويُعيد خريطتها بالاسم المجرَّد."""
    subjects: dict[str, Subject] = {}
    for name, pedagogy in SUBJECTS:
        full_name = f"{FULL_NAME_PREFIX}{name}"
        subject = Subject.objects.filter(school=school, name_ar=full_name).first()
        if subject is None:
            subject = Subject.objects.create(school=school, name_ar=full_name, pedagogy=pedagogy)
        subjects[name] = subject
    return subjects


def _active_assignments(school: School, year: str, teacher: CustomUser) -> QuerySet:
    """إسناداتُ المعلّم النشطة في العام."""
    return SubjectClassAssignment.objects.filter(
        school=school, teacher=teacher, academic_year=year, is_active=True, deleted_at__isnull=True
    )


def _pair_second_teacher(school: School, year: str, subjects: dict[str, Subject]) -> int:
    """المدرسةُ الأولى: «teacher» يملكه `seed_preview_teacher_classes` (جناحُ المشرف)، فيُضاف معلّمٌ ثانٍ في شُعبه نفسِها.

    بمادّةٍ حرّةٍ في كلّ شعبة؛ ومن له إسنادٌ قائمٌ لا يُزاد عليه.
    """
    first = _preview_person(school, "teacher")
    second = _preview_person(school, "ese_teacher")
    if first is None or second is None or _active_assignments(school, year, second).exists():
        return 0
    added = 0
    class_ids = _active_assignments(school, year, first).values_list("class_group_id", flat=True)
    for class_id in set(class_ids):
        taken = set(
            SubjectClassAssignment.objects.filter(
                school=school, class_group_id=class_id, academic_year=year
            ).values_list("subject_id", flat=True)
        )
        subject = next((s for s in subjects.values() if s.pk not in taken), None)
        if subject is None:
            continue
        SubjectClassAssignment.objects.create(
            school=school,
            class_group_id=class_id,
            subject=subject,
            teacher=second,
            academic_year=year,
            weekly_periods=WEEKLY_PERIODS,
        )
        added += 1
    return added


def _seed_assignments(school: School, year: str, subjects: dict[str, Subject]) -> int:
    """خطّةُ المدرسة الوهميّة الثانية: من له إسنادٌ قائمٌ لا يُزاد عليه؛ يُعيد عددَ ما أُضيف الآن."""
    classes = list(
        ClassGroup.objects.filter(school=school, academic_year=year, is_active=True).order_by(
            "grade", "section", "pk"
        )[:CLASSES_CONSIDERED]
    )
    added = 0
    for role, indexes, names in TEACHING_PLAN:
        teacher = _preview_person(school, role)
        if teacher is None or _active_assignments(school, year, teacher).exists():
            continue
        for index in indexes:
            if index >= len(classes):
                continue
            for name in names:
                _, created = SubjectClassAssignment.objects.get_or_create(
                    school=school,
                    class_group=classes[index],
                    subject=subjects[name],
                    teacher=teacher,
                    academic_year=year,
                    is_active=True,
                    defaults={"weekly_periods": WEEKLY_PERIODS},
                )
                added += int(created)
    return added


def _seed_department(school: School) -> str:
    """قسمُ المنسّق الوهميّ مع معلّميه؛ يُعيد ملاحظةً للتقرير."""
    coordinator = _preview_person(school, "coordinator")
    if coordinator is None:
        return "قسمٌ: لا منسّقَ وهميّاً"
    department, _ = Department.objects.get_or_create(
        school=school,
        code=DEPARTMENT_CODE,
        defaults={"name": DEPARTMENT_NAME, "head": coordinator},
    )
    people = [coordinator]
    for role in ("teacher", "ese_teacher"):
        teacher = _preview_person(school, role)
        if teacher is not None:
            people.append(teacher)
    Membership.objects.filter(
        school=school,
        user__in=people,
        is_active=True,
        role__name__in=("coordinator", "teacher", "ese_teacher"),
    ).update(department_obj=department)
    return f"قسمُ المنسّق مع {len(people) - 1} معلّماً"


def _grant_officer(school: School) -> bool:
    """يمنح مديرَ المعاينة صلاحيةَ مسؤول التقرير الشهري (المنحُ المكرَّر لا يكرّر شيئاً)."""
    principal = _preview_person(school, "principal")
    if principal is None:
        return False
    capability_grants.grant(
        user=principal, capability=CAPABILITY, by=principal, reason=GRANT_REASON
    )
    return True


def seed_teaching(school: School, *, with_department: bool) -> str:
    """يبذر التدريس لمدرسة المعاينة ويُعيد سطرَ الحالة؛ متساوي الأثر."""
    year = academic_year_for_school(school)
    subjects = _seed_subjects(school)
    assign = _seed_assignments if with_department else _pair_second_teacher
    added = assign(school, year, subjects)
    parts = [f"تدريسُ المعاينة ({school.code}): مواد {len(subjects)}؛ إسنادٌ جديد {added}"]
    if with_department:
        parts.append(_seed_department(school))
    if _grant_officer(school):
        parts.append("صلاحيةُ التقرير الشهري للمدير")
    return "؛ ".join(parts) + "."


class Command(BaseCommand):
    help = "بذرُ التدريس لمدرسة المعاينة (مواد وإسنادٌ وقسمٌ وصلاحية التقرير الشهري) — المعاينةُ وحدَها، متساوي الأثر."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--school", required=True, help="رمزُ المدرسة في المعاينة")
        parser.add_argument(
            "--with-department",
            action="store_true",
            help="يُنشئ قسمَ المنسّق مع معلّميه (مدرسةُ المعاينة الثانية)",
        )
        parser.add_argument(
            "--subjects-only",
            action="store_true",
            help="المواد وحدها (تسبق إسنادَ المعلّم في المدرسة الأولى)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not in_preview_environment():
            raise CommandError("رُفض: ليست بيئةَ معاينة")
        school = School.objects.filter(code=options["school"], is_active=True).first()
        if school is None:
            raise CommandError("لا مدرسةَ نشطةً بهذا الرمز")
        if options["subjects_only"]:
            _seed_subjects(school)
            return
        try:
            note = seed_teaching(school, with_department=bool(options["with_department"]))
        except capability_grants.GrantError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(note)
