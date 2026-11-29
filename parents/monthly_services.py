"""كتاباتُ «التقرير الشهري» (W-20261129-003): الدورةُ والسطورُ والتذكير.

كلُّ كتابةِ سطرٍ تقفل صفَّ الدورة وتتحقّق أنّها مفتوحة، فلا إدخالَ بعد الإغلاق.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from typing import Any

from django.db import transaction
from django.http import HttpRequest
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from core import capability_grants
from core.models import School
from notifications.models import InAppNotification

from .models import MonthlyReportCycle, MonthlyReportEntry
from .monthly_selectors import CAPABILITY, Load, open_cycle, teacher_loads


class MonthlyReportError(Exception):
    """رفضٌ برسالةٍ للمستخدم."""


def set_officer(user: Any, by: Any, reason: str, revoke: bool, request: HttpRequest) -> None:
    """منحُ الصلاحية أو سحبُها بالكاتب الوحيد للقدرات المفوَّضة (بسببٍ وتدقيق)."""
    action = capability_grants.revoke if revoke else capability_grants.grant
    try:
        action(user=user, capability=CAPABILITY, by=by, reason=reason, request=request)
    except capability_grants.GrantError as exc:
        raise MonthlyReportError(str(exc)) from exc


def _deadline(raw: str) -> datetime:
    try:
        value = parse_datetime(raw or "")
    except ValueError:
        value = None
    if value is None:
        raise MonthlyReportError("أدخل موعد الإغلاق.")
    if timezone.is_naive(value):
        value = timezone.make_aware(value)
    if value <= timezone.now():
        raise MonthlyReportError("موعد الإغلاق يجب أن يكون في المستقبل.")
    return value


def create_cycle(
    school: School, month_raw: str, period_line: str, closes_raw: str, by: Any
) -> MonthlyReportCycle:
    try:
        year, month = (month_raw or "").split("-")
        first = date(int(year), int(month), 1)
    except ValueError as exc:
        raise MonthlyReportError("اختر الشهر.") from exc
    line = (period_line or "").strip()[:160]
    if not line:
        raise MonthlyReportError("أدخل سطر الفترة.")
    closes_at = _deadline(closes_raw)
    with transaction.atomic():
        School.objects.select_for_update().get(pk=school.pk)
        if open_cycle(school) is not None:
            raise MonthlyReportError("توجد دورةٌ مفتوحة — أغلقها أوّلًا.")
        if MonthlyReportCycle.objects.filter(school=school, month=first).exists():
            raise MonthlyReportError("لهذا الشهر دورةٌ سابقة — أعد فتحها.")
        return MonthlyReportCycle.objects.create(
            school=school, month=first, period_line=line, closes_at=closes_at, opened_by=by
        )


def close_cycle(cycle: MonthlyReportCycle) -> None:
    if cycle.closed_at is None:
        cycle.closed_at = timezone.now()
        cycle.save(update_fields=["closed_at"])


def reopen_cycle(cycle: MonthlyReportCycle, closes_raw: str) -> None:
    closes_at = _deadline(closes_raw)
    with transaction.atomic():
        School.objects.select_for_update().get(pk=cycle.school_id)
        current = open_cycle(cycle.school)
        if current is not None and current.pk != cycle.pk:
            raise MonthlyReportError("توجد دورةٌ أخرى مفتوحة — أغلقها أوّلًا.")
        cycle.closed_at = None
        cycle.closes_at = closes_at
        cycle.save(update_fields=["closed_at", "closes_at"])


def _locked_open(cycle: MonthlyReportCycle) -> None:
    locked = MonthlyReportCycle.objects.select_for_update().get(pk=cycle.pk)
    if not locked.is_open:
        raise MonthlyReportError("أُغلقت الدورة — لا تعديل إلا بإعادة فتحها.")


def _check_levels(academic: str, behavior: str) -> None:
    if academic and academic not in dict(MonthlyReportEntry.ACADEMIC):
        raise MonthlyReportError("مستوى أكاديمي غير معروف.")
    if behavior and behavior not in dict(MonthlyReportEntry.BEHAVIOR):
        raise MonthlyReportError("مستوى سلوكي غير معروف.")


def save_row(
    cycle: MonthlyReportCycle,
    load: Load,
    student_id: str,
    academic: str,
    behavior: str,
    notes: Iterable[str],
    by: Any,
) -> None:
    enrollment = next((e for e in load.enrollments if str(e.student_id) == student_id), None)
    if enrollment is None:
        raise MonthlyReportError("الطالب ليس في هذه الشعبة والمادة.")
    _check_levels(academic, behavior)
    chosen = set(notes)
    with transaction.atomic():
        _locked_open(cycle)
        MonthlyReportEntry.objects.update_or_create(
            cycle=cycle,
            student_id=enrollment.student_id,
            class_group=load.class_group,
            subject=load.subject,
            defaults={
                "school_id": cycle.school_id,
                "academic": academic,
                "behavior": behavior,
                "notes": [key for key, _label in MonthlyReportEntry.NOTES if key in chosen],
                "updated_by": by,
            },
        )


def fill_all(
    cycle: MonthlyReportCycle,
    load: Load,
    academic: str,
    behavior: str,
    overwrite: bool,
    by: Any,
) -> int:
    """«تعبئة الجميع»: تملأ الفارغَ وحدَه، ولا تطمس المُدخَلَ إلا بتأكيدٍ صريح."""
    _check_levels(academic, behavior)
    values = {k: v for k, v in (("academic", academic), ("behavior", behavior)) if v}
    if not values:
        raise MonthlyReportError("اختر قيمةً للتعبئة.")
    changed = 0
    with transaction.atomic():
        _locked_open(cycle)
        for enrollment in load.enrollments:
            entry, _created = MonthlyReportEntry.objects.get_or_create(
                cycle=cycle,
                student_id=enrollment.student_id,
                class_group=load.class_group,
                subject=load.subject,
                defaults={"school_id": cycle.school_id},
            )
            updates = {k: v for k, v in values.items() if overwrite or not getattr(entry, k)}
            if updates:
                for name, value in updates.items():
                    setattr(entry, name, value)
                entry.updated_by = by
                entry.save()
                changed += 1
    return changed


def remind_incomplete(cycle: MonthlyReportCycle) -> int:
    """إشعارٌ داخل المنصّة لكلّ معلّمٍ لم يُكمل — لا رسائلَ خارجيّة."""
    if not cycle.is_open:
        raise MonthlyReportError("التذكير أثناء فتح الدورة فقط.")
    pending = {
        load.teacher.pk for load in teacher_loads(cycle.school, cycle=cycle) if not load.complete
    }
    deadline = timezone.localtime(cycle.closes_at)
    InAppNotification.objects.bulk_create(
        [
            InAppNotification(
                user_id=teacher_id,
                school_id=cycle.school_id,
                title="تذكير: التقرير الشهري",
                body=f"أكمل رصد طلابك قبل {deadline:%Y/%m/%d %H:%M}.",
                event_type="general",
                related_url=reverse("monthly_report_mine"),
            )
            for teacher_id in pending
        ]
    )
    return len(pending)
