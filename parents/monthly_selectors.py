"""قراءاتُ «التقرير الشهري» (W-20261129-003): من يدير، وشعبُ المعلّم، ونسبُ الإنجاز."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.http import Http404
from django.utils import timezone

from core import capability_grants
from core.academic_calendar import academic_year_for_school
from core.developer_access import can_use_developer_tools
from core.models import (
    CapabilityGrant,
    ElectiveGroupMembership,
    Membership,
    School,
    StudentEnrollment,
)
from core.permissions import get_department_teacher_ids
from operations.models import ScheduleSlot, SubjectClassAssignment

from .models import MonthlyReportCycle, MonthlyReportEntry

CAPABILITY = "monthly_report.manage"


@dataclass
class Load:
    """شعبةٌ ومادّةٌ من إسناد معلّمٍ، مع طلابها وما اكتمل منهم."""

    teacher: Any
    class_group: Any
    subject: Any
    enrollments: list[StudentEnrollment]
    done: int = 0

    @property
    def total(self) -> int:
        return len(self.enrollments)

    @property
    def percent(self) -> int:
        return self.done * 100 // self.total if self.total else 0

    @property
    def complete(self) -> bool:
        return self.done >= self.total


def is_officer(user: Any, school: School) -> bool:
    """مسؤولُ التقرير الشهري: منحٌ فعّالٌ في المدرسة، أو مطوّرُ المنصّة."""
    if can_use_developer_tools(user):
        return True
    return CapabilityGrant.objects.filter(
        school=school, user=user, capability=CAPABILITY, revoked_at__isnull=True
    ).exists()


def can_grant_officer(user: Any) -> bool:
    """من يمنح «مسؤول التقرير الشهري»: هو نفسُه مانحُ القدرات المفوَّضة."""
    return capability_grants.can_manage(user)


def coordinator_teacher_ids(user: Any) -> set[Any]:
    """معلّمو قسم المنسّق — ولا شيءَ لغير المنسّق."""
    if user.get_role() != "coordinator":
        return set()
    return get_department_teacher_ids(user) or set()


def open_cycle(school: School) -> MonthlyReportCycle | None:
    return MonthlyReportCycle.objects.filter(
        school=school, closed_at__isnull=True, closes_at__gt=timezone.now()
    ).first()


def cycles(school: School) -> list[MonthlyReportCycle]:
    return list(MonthlyReportCycle.objects.filter(school=school))


def cycle_or_404(school: School, cycle_id: UUID) -> MonthlyReportCycle:
    cycle = MonthlyReportCycle.objects.filter(school=school, pk=cycle_id).first()
    if cycle is None:
        raise Http404
    return cycle


def teacher_loads(
    school: School,
    teacher_ids: Iterable[Any] | None = None,
    cycle: MonthlyReportCycle | None = None,
) -> list[Load]:
    """أحمالُ المعلّمين من الإسناد النشط للعام الجاري، بعددِ استعلاماتٍ ثابت."""
    assignments = SubjectClassAssignment.objects.filter(
        school=school,
        is_active=True,
        teacher__isnull=False,
        academic_year=academic_year_for_school(school),
    ).select_related("teacher", "class_group", "subject")
    if teacher_ids is not None:
        assignments = assignments.filter(teacher_id__in=list(teacher_ids))
    rows = list(
        assignments.order_by(
            "teacher__full_name", "class_group__grade", "class_group__section", "subject__name_ar"
        )
    )
    class_ids = {row.class_group_id for row in rows}

    roster: dict[Any, list[StudentEnrollment]] = defaultdict(list)
    for enrollment in (
        StudentEnrollment.objects.filter(class_group_id__in=class_ids, is_active=True)
        .select_related("student")
        .order_by("student__full_name")
    ):
        roster[enrollment.class_group_id].append(enrollment)

    # المادّةُ الاختياريّة: أعضاءُ مجموعتها وحدَهم إن سُجّلوا، وإلا الشعبةُ كلُّها.
    labels: dict[tuple[Any, Any, Any], set[str]] = defaultdict(set)
    for teacher_id, class_id, subject_id, label in (
        ScheduleSlot.objects.filter(school=school, class_group_id__in=class_ids, is_active=True)
        .exclude(elective_group="")
        .values_list("teacher_id", "class_group_id", "subject_id", "elective_group")
    ):
        labels[(teacher_id, class_id, subject_id)].add(label)
    members: dict[tuple[Any, str], set[Any]] = defaultdict(set)
    for class_id, label, enrollment_id in ElectiveGroupMembership.objects.filter(
        enrollment__class_group_id__in=class_ids
    ).values_list("enrollment__class_group_id", "group_label", "enrollment_id"):
        members[(class_id, label)].add(enrollment_id)

    filled: set[tuple[Any, Any, Any]] = set()
    if cycle is not None:
        filled = set(
            MonthlyReportEntry.objects.filter(cycle=cycle, class_group_id__in=class_ids)
            .exclude(academic="")
            .exclude(behavior="")
            .values_list("student_id", "class_group_id", "subject_id")
        )

    loads: dict[tuple[Any, Any, Any], Load] = {}
    for row in rows:
        key = (row.teacher_id, row.class_group_id, row.subject_id)
        chosen: set[Any] = set()
        for label in labels.get(key, ()):
            chosen |= members.get((row.class_group_id, label), set())
        enrollments = [e for e in roster[row.class_group_id] if not chosen or e.pk in chosen]
        done = sum(
            (e.student_id, row.class_group_id, row.subject_id) in filled for e in enrollments
        )
        loads[key] = Load(row.teacher, row.class_group, row.subject, enrollments, done)
    return list(loads.values())


def own_load_or_404(
    school: School,
    user: Any,
    class_id: UUID,
    subject_id: UUID,
    cycle: MonthlyReportCycle,
) -> Load:
    """حملُ المعلّم نفسِه — غيرُ المُسنَد إليه لا يُرى ولا يُعدَّل."""
    for load in teacher_loads(school, [user.pk], cycle):
        if load.class_group.pk == class_id and load.subject.pk == subject_id:
            return load
    raise Http404


def entry_rows(
    cycle: MonthlyReportCycle, load: Load
) -> list[tuple[Any, MonthlyReportEntry | None]]:
    """(الطالب، سطرُه إن وُجد) بترتيب الأسماء."""
    entries = {
        entry.student_id: entry
        for entry in MonthlyReportEntry.objects.filter(
            cycle=cycle, class_group=load.class_group, subject=load.subject
        )
    }
    return [(e.student, entries.get(e.student_id)) for e in load.enrollments]


def grant_candidates(school: School) -> list[Any]:
    """كادرُ المدرسة النشط (لا طلبةَ ولا أولياءَ أمور)."""
    memberships = (
        Membership.objects.filter(school=school, is_active=True)
        .exclude(role__name__in=["student", "parent"])
        .select_related("user")
        .order_by("user__full_name")
    )
    return list({m.user_id: m.user for m in memberships}.values())


def officer_grants(school: School) -> list[CapabilityGrant]:
    return list(
        CapabilityGrant.objects.filter(
            school=school, capability=CAPABILITY, revoked_at__isnull=True
        ).select_related("user")
    )


def candidate_or_404(school: School, user_id: str) -> Any:
    for user in grant_candidates(school):
        if str(user.pk) == user_id:
            return user
    raise Http404
