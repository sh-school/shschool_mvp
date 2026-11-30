"""كتاباتُ «التقرير الشهري» (W-20261129-003): الدورةُ والسطورُ والتذكير.

كلُّ كتابةِ سطرٍ تقفل صفَّ الدورة وتتحقّق أنّها مفتوحة، فلا إدخالَ بعد الإغلاق.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import date, datetime
from typing import Any

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from core import capability_grants
from core.models import School
from notifications.models import InAppNotification

from . import report_services
from .models import MonthlyReportCycle, MonthlyReportEntry, ParentReportBatch
from .monthly_dashboard import reminder_scope
from .monthly_pdf import report_pdf, signers_for
from .monthly_selectors import (
    CAPABILITY,
    Load,
    missing_loads,
    open_cycle,
    student_reports,
)
from .report_export import month_label

logger = logging.getLogger(__name__)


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
        # إعادةُ الفتح تُسقط الاعتماد؛ دفعةُ الروابط تبقى فلا تتكرّر عند إعادة التوليد.
        cycle.approved_at = None
        cycle.approved_by = None
        cycle.generated_at = None
        cycle.save(
            update_fields=["closed_at", "closes_at", "approved_at", "approved_by", "generated_at"]
        )


def _links_batch(cycle: MonthlyReportCycle, by: Any) -> ParentReportBatch:
    """دفعةُ روابط الدورة: القائمةُ نفسُها ما لم تُلغَ، وإلا دفعةٌ بعنوانٍ غيرِ مستعمَل."""
    if cycle.batch is not None and cycle.batch.revoked_at is None:
        return cycle.batch
    base = f"التقرير الشهري — {month_label(cycle.month)}"
    title, number = base, 1
    while ParentReportBatch.objects.filter(school=cycle.school, title=title).exists():
        number += 1
        title = f"{base} ({number})"
    return ParentReportBatch.objects.create(
        school=cycle.school, title=title, created_by=by, report_month=cycle.month
    )


def approve_cycle(cycle: MonthlyReportCycle, by: Any, ack_missing: bool) -> None:
    """الاعتمادُ (أو إعادةُ التوليد): للمغلقة وحدَها، والنواقصُ تحتاج إقراراً، والتوليدُ في الخلفيّة."""
    from .tasks import generate_monthly_reports

    with transaction.atomic():
        MonthlyReportCycle.objects.select_for_update().get(pk=cycle.pk)
        cycle.refresh_from_db()
        if cycle.is_open:
            raise MonthlyReportError("أغلق الدورة قبل الاعتماد.")
        if not ack_missing and missing_loads(cycle.school, cycle):
            raise MonthlyReportError("توجد مواد غير مرصودة — أقر بظهورها «—» قبل الاعتماد.")
        cycle.batch = _links_batch(cycle, by)
        cycle.approved_at = timezone.now()
        cycle.approved_by = by
        cycle.generated_at = None
        cycle.failed_count = 0
        cycle.save(
            update_fields=["batch", "approved_at", "approved_by", "generated_at", "failed_count"]
        )
        args = (str(cycle.pk), str(cycle.school_id))
        transaction.on_commit(lambda: generate_monthly_reports.delay(*args))


def generate_reports(cycle: MonthlyReportCycle) -> int:
    """ملفٌّ ورابطٌ لكلّ طالب؛ إعادتُه آمنة: الرابطُ واحدٌ لكلّ (دفعة، طالب)."""
    batch = cycle.batch
    if cycle.approved_at is None or batch is None:
        raise MonthlyReportError("لا توليد قبل الاعتماد.")
    done = failed = 0
    # اسما الموقِّعَين يُحسبان مرّةً للدورة لا لكلّ طالب.
    signers = signers_for(cycle.school)
    for report, student in student_reports(cycle):
        try:
            data = report_pdf(cycle, report, signers)
        except Exception:  # noqa: BLE001 — طالبٌ واحدٌ لا يوقف البقيّة؛ العددُ يظهر للمسؤول
            logger.exception("تعذّر توليد تقرير شهريّ في الدورة %s", cycle.pk)
            failed += 1
            continue
        with transaction.atomic():
            ParentReportBatch.objects.select_for_update().get(pk=batch.pk)
            link = batch.links.filter(student=student).first()
            report_services.store_report(batch, student, data, link)
        done += 1
    cycle.generated_at = timezone.now()
    cycle.failed_count = failed
    cycle.save(update_fields=["generated_at", "failed_count"])
    return done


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


def send_reminders(cycle: MonthlyReportCycle, user: Any, target_id: str = "") -> int:
    """إشعارٌ داخل المنصّة لمن يحقّ للمستخدم تذكيرُه وعليه نواقص — لا رسائلَ خارجيّة.

    القاعدةُ في `monthly_dashboard.reminder_scope`، والمنعُ هنا في الخادم.
    """
    scope = reminder_scope(cycle, user)
    if not scope.allowed or (target_id and target_id not in {str(pk) for pk in scope.allowed}):
        raise PermissionDenied
    if not cycle.is_open:
        raise MonthlyReportError("التذكير أثناء فتح الدورة فقط.")
    targets = {
        pk: kind for pk, kind in scope.pending.items() if not target_id or str(pk) == target_id
    }
    if not targets:
        raise MonthlyReportError("لا نواقص تستدعي التذكير.")
    deadline = f"{timezone.localtime(cycle.closes_at):%Y/%m/%d %H:%M}"
    texts = {
        "teacher": ("أكمل رصد طلابك", reverse("monthly_report_mine")),
        "coordinator": (
            "تابع إنجاز معلمي قسمك",
            reverse("monthly_report_progress", args=[cycle.pk]),
        ),
    }
    InAppNotification.objects.bulk_create(
        [
            InAppNotification(
                user_id=user_id,
                school_id=cycle.school_id,
                title="تذكير: التقرير الشهري",
                body=f"{texts[kind][0]} قبل {deadline}.",
                event_type="general",
                related_url=texts[kind][1],
            )
            for user_id, kind in targets.items()
        ]
    )
    return len(targets)
