"""قراءاتُ «التقرير الشهري» (W-20261129-003): من يدير، وشعبُ المعلّم، ونسبُ الإنجاز."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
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
from .monthly_pdf import StudentReport, SubjectLine
from .report_selectors import GRADES

CAPABILITY = "monthly_report.manage"


@dataclass
class Load:
    """شعبةٌ ومادّةٌ من إسناد معلّمٍ، مع طلابها وما اكتمل منهم."""

    teacher: Any
    class_group: Any
    subject: Any
    enrollments: list[StudentEnrollment]
    done: int = 0
    last_at: datetime | None = None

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

    # المكتملُ أكاديميٌّ وسلوكيٌّ معاً (الملاحظةُ لا تدخل)، و`touched` آخرُ إدخالٍ ولو ناقصاً.
    filled: set[tuple[Any, Any, Any]] = set()
    touched: dict[tuple[Any, Any, Any], datetime] = {}
    if cycle is not None:
        for student_id, class_id, subject_id, academic, behavior, updated_at in (
            MonthlyReportEntry.objects.filter(cycle=cycle, class_group_id__in=class_ids)
            .exclude(academic="", behavior="")
            .values_list(
                "student_id", "class_group_id", "subject_id", "academic", "behavior", "updated_at"
            )
        ):
            touched[(student_id, class_id, subject_id)] = updated_at
            if academic and behavior:
                filled.add((student_id, class_id, subject_id))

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
        times = [
            touched[entry_key]
            for e in enrollments
            if (entry_key := (e.student_id, row.class_group_id, row.subject_id)) in touched
        ]
        last_at = max(times, default=None)
        loads[key] = Load(row.teacher, row.class_group, row.subject, enrollments, done, last_at)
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


def _report_loads(school: School, cycle: MonthlyReportCycle) -> list[Load]:
    loads = teacher_loads(school, cycle=cycle)
    return [load for load in loads if load.class_group.grade in GRADES]


def missing_loads(school: School, cycle: MonthlyReportCycle) -> list[Load]:
    """ما لم يكتمل رصدُه — يظهر في التقرير «—»."""
    return [load for load in _report_loads(school, cycle) if not load.complete]


def student_reports(cycle: MonthlyReportCycle) -> list[tuple[StudentReport, Any]]:
    """(تقريرُ الطالب، الطالب) لكلّ طالبٍ في أحمال الصفوف 7–12، بعددِ استعلاماتٍ ثابت."""
    entries = {
        (e.student_id, e.class_group_id, e.subject_id): e
        for e in MonthlyReportEntry.objects.filter(cycle=cycle)
    }
    reports: dict[Any, tuple[StudentReport, Any]] = {}
    seen: set[tuple[Any, Any, Any]] = set()
    for load in _report_loads(cycle.school, cycle):
        for enrollment in load.enrollments:
            key = (enrollment.student_id, load.class_group.pk, load.subject.pk)
            # مادّةٌ يشترك فيها معلّمان سطرٌ واحد.
            if key in seen:
                continue
            seen.add(key)
            student = enrollment.student
            if student.pk not in reports:
                blank = StudentReport(student.pk, student.full_name, str(load.class_group), [])
                reports[student.pk] = (blank, student)
            line = SubjectLine(load.subject.name_ar)
            entry = entries.get(key)
            if entry is not None:
                line.academic = entry.academic
                line.behavior = entry.behavior
                line.notes = tuple(entry.notes)
            reports[student.pk][0].lines.append(line)
    for report, _student in reports.values():
        report.lines.sort(key=lambda item: item.subject)
    return sorted(reports.values(), key=lambda pair: (pair[0].class_label, pair[0].name))


def student_report_or_404(cycle: MonthlyReportCycle, student_id: str) -> StudentReport:
    for report, _student in student_reports(cycle):
        if str(report.student_id) == student_id:
            return report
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
