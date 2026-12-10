"""تسجيلُ المتابعة الشهرية لإجراءات الخطة (W-20261210-002) — لصاحب الخطة وحده.

الخدمةُ تتحقق من البوّابة والصاحب والشهر بنفسها ولا تثق بمعرّفٍ مرسَل؛ والطلبُ كلُّه أو لا شيء، ولا
يُكتب إلا ما تغيّر. السجلّ بالمعرّفات والأعداد فقط (PDPPL): لا نصَّ ملاحظةٍ ولا إجراء.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone

from core.audit_repr import masked_repr
from core.models import AuditLog, CustomUser

from .school_plan_action_status import current_month, selectable_months
from .school_plan_actions_models import MONTH_STATUS, NOTE_MAX, SchoolPlanActionMonth
from .school_plan_actions_services import _locked
from .school_plans_catalog import is_content_pilot
from .school_plans_models import SchoolPlan

#: خانةٌ مرسَلة: (الحالة، الملاحظة) بمعرّف الخانة مفتاحًا.
Entries = dict[str, tuple[str, str]]

_STATUSES = frozenset(value for value, _label in MONTH_STATUS)


class FollowupError(ValueError):
    """طلبُ متابعةٍ مرفوضٌ كلُّه — رسالتُه عربيةٌ تُعرض للمستخدم."""


def parse_month(raw: str) -> date | None:
    """«YYYY-MM» ← اليومُ الأول من الشهر، أو None لما لا يُقرأ."""
    try:
        year, _sep, month = raw.partition("-")
        return date(int(year), int(month), 1)
    except ValueError:
        return None


def check_month(plan: SchoolPlan, month: date) -> None:
    """الشهرُ من أشهر العام ولا يتجاوز الجاري، وإلا `FollowupError`."""
    if month not in selectable_months(plan.academic_year, current_month()):
        raise FollowupError("الشهر خارج الأشهر المتاحة للتسجيل")


def check_owner(plan: SchoolPlan, user: CustomUser) -> None:
    """البوّابةُ ثم الصاحب: خارج البوّابة رفضٌ، وغيرُ الصاحب (ولو مديرًا) 403."""
    if not is_content_pilot(plan.code):
        raise FollowupError("هذه الخطة خارج تجربة الإجراءات")
    if plan.owner_id is None or plan.owner_id != user.pk:
        raise PermissionDenied


def _validated(entries: Entries) -> Entries:
    clean: Entries = {}
    for slot_id, (status, note) in entries.items():
        text = note.strip()
        if status not in _STATUSES:
            raise FollowupError("حالةٌ غير معروفة في النموذج؛ أعد فتح الصفحة")
        if len(text) > NOTE_MAX:
            raise FollowupError(f"الملاحظة أطول من {NOTE_MAX} حرفًا")
        clean[slot_id] = (status, text)
    return clean


def _audit(plan: SchoolPlan, user: CustomUser, month: date, changed: int, request: Any) -> None:
    """الحدثُ ومعرّفُ الخطة والشهرُ (ISO) وعددُ التغييرات فقط."""
    AuditLog.log(
        user=user,
        action="update",
        model_name="other",
        object_id=plan.pk,
        object_repr=masked_repr(plan),
        changes={"event": "month_followup", "month": month.isoformat(), "changed": changed},
        request=request,
    )


def record_month(
    plan: SchoolPlan,
    user: CustomUser,
    month: date,
    entries: Entries,
    request: HttpRequest | None = None,
) -> int:
    """يحفظ متابعةَ الشهر ويعيد عددَ الخانات التي تغيّرت (كلُّه أو لا شيء)."""
    check_owner(plan, user)
    check_month(plan, month)
    clean = _validated(entries)
    now = timezone.now()
    with transaction.atomic():
        locked = _locked(plan)
        check_owner(locked, user)  # الصاحبُ قد تغيّر بين القراءة والقفل
        # لا يُقبل معرّفٌ خارج خانات (الخطة، الشهر، المدرسة) الحيّة، ولو كان من الخطة نفسها بعد إعادة استيراد
        live = {
            str(slot.pk): slot
            for slot in SchoolPlanActionMonth.objects.select_for_update().filter(
                school=locked.school_id,
                action__plan=locked,
                action__is_deleted=False,
                month=month,
            )
        }
        if not set(clean) <= set(live):
            raise FollowupError("النموذج قديم أو يخص شهرًا آخر؛ أعد فتح الصفحة")
        changed: list[SchoolPlanActionMonth] = []
        for slot_id, (status, note) in clean.items():
            slot = live[slot_id]
            if (slot.status, slot.note) != (status, note):
                slot.status, slot.note = status, note
                slot.updated_by, slot.updated_at = user, now
                changed.append(slot)
        if changed:
            SchoolPlanActionMonth.all_objects.bulk_update(
                changed, ["status", "note", "updated_by", "updated_at"]
            )
            _audit(locked, user, month, len(changed), request)
    return len(changed)
