"""كتاباتُ الخطط المدرسية: صفوفُ العام والإسنادُ ودورةُ الحالة.

الانتقالاتُ هنا وحدَها، داخل معاملةٍ بقفل الصفّ. السجلّاتُ والإشعاراتُ بالمعرّفات والرموز فقط:
لا أسماءَ ولا نصوصَ حرّةً ولا أسماءَ ملفّات (PDPPL). والصلاحيةُ تُفحص في العرض قبل الاستدعاء،
ويعيد الاعتمادُ والإعادةُ فحصَها بعد القفل (الصاحبُ قد يتغيّر بينهما).
"""

from __future__ import annotations

import logging
import uuid
from pathlib import PurePath
from typing import Any

from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.core.files.base import File
from django.db import transaction
from django.db.models import Max
from django.http import HttpRequest
from django.urls import reverse
from django.utils import timezone

from core.audit_repr import masked_repr
from core.models import AuditLog, CustomUser, Department, School

from . import school_plans_selectors as selectors
from .evidence_files import screen_evidence
from .school_plans_catalog import DEPARTMENT_CODE, SINGLE_CODES, VICE_PLAN_ROLES
from .school_plans_models import (
    APPROVED,
    RETURN_REASON_MAX,
    RETURNED,
    UPLOADED,
    SchoolPlan,
    SchoolPlanFile,
)

logger = logging.getLogger(__name__)


class SchoolPlanError(ValueError):
    """مُدخَلٌ أو انتقالُ حالةٍ مرفوض — رسالتُه تُعرض للمستخدم."""


def _forget_owner(*user_ids: Any) -> None:
    keys = [selectors.owner_cache_key(pk) for pk in user_ids if pk]
    if keys:
        transaction.on_commit(lambda: cache.delete_many(keys))


@transaction.atomic
def ensure_year_plans(school: School, year: str) -> None:
    """صفٌّ لكلّ خطةٍ مفردةٍ ولكلّ قسمٍ نشط — متساويةُ الأثر: لا تحذف ولا تغيّر صاحبًا."""
    existing = set(
        SchoolPlan.all_objects.filter(school=school, academic_year=year).values_list(
            "code", "department_id"
        )
    )
    missing = [
        SchoolPlan(school=school, academic_year=year, code=code)
        for code in SINGLE_CODES
        if (code, None) not in existing
    ]
    missing += [
        SchoolPlan(
            school=school,
            academic_year=year,
            code=DEPARTMENT_CODE,
            department=department,
            owner_id=department.head_id,
        )
        for department in Department.objects.filter(school=school, is_active=True)
        if (DEPARTMENT_CODE, department.pk) not in existing
    ]
    if missing:
        SchoolPlan.objects.bulk_create(missing, ignore_conflicts=True)
        _forget_owner(*(plan.owner_id for plan in missing))


def _locked(plan: SchoolPlan) -> SchoolPlan:
    return SchoolPlan.objects.select_for_update().get(pk=plan.pk, school=plan.school_id)


def _audit(plan: SchoolPlan, action: str, event: str, request: HttpRequest) -> None:
    AuditLog.log(
        user=request.user,
        action=action,
        model_name="other",
        object_id=plan.pk,
        object_repr=masked_repr(plan),
        changes={"event": event, "code": plan.code, "status": plan.status},
        request=request,
    )


def log_download(plan: SchoolPlan, request: HttpRequest) -> None:
    """كلُّ تنزيلٍ لملف خطةٍ يُكتب في سجلّ المراجعة (بالمعرّفات والرموز)."""
    _audit(plan, "view", "download", request)


def _notify(plan: SchoolPlan, recipients: list[CustomUser], title: str, url: str) -> None:
    """عنوانٌ ورابطٌ فقط — وتعذُّرُ الإشعار لا يُسقط العملية."""
    if not recipients:
        return
    try:
        from notifications.hub import NotificationHub

        NotificationHub.dispatch(
            event_type="observation",
            school=plan.school,
            recipients=recipients,
            title=title,
            related_url=url,
            related_object_id=str(plan.pk),
        )
    except Exception:  # noqa: BLE001 — الإشعار لا يُسقط العملية
        logger.error("school_plan_notify_failed id=%s", plan.pk)


def _approvers(plan: SchoolPlan, actor: CustomUser) -> list[CustomUser]:
    """المديرُ، ونائبُ القسم إلا في خطتي النائبين؛ بلا صاحب الخطة ولا الرافع."""
    roles = ["principal"]
    if plan.code not in VICE_PLAN_ROLES:
        roles.append(selectors.SECTION_ROLE[plan.section])
    people = selectors.staff_queryset(plan.school, tuple(roles))
    return list(people.exclude(pk__in=[pk for pk in (plan.owner_id, actor.pk) if pk]))


@transaction.atomic
def assign_owner(plan: SchoolPlan, owner_id: str, request: HttpRequest) -> bool:
    """يُسند الخطةَ لموظّفٍ نشط (أو يرفع الإسناد بالفارغ). يعيد هل تغيّر شيء."""
    owner: CustomUser | None = None
    if owner_id:
        try:
            wanted = uuid.UUID(owner_id)
        except ValueError:
            raise SchoolPlanError("اختر موظفًا من القائمة.") from None
        owner = selectors.staff_queryset(plan.school).filter(pk=wanted).first()
        if owner is None:
            raise SchoolPlanError("اختر موظفًا نشطًا من المدرسة.")
    locked = _locked(plan)
    previous = locked.owner_id
    if previous == (owner.pk if owner else None):
        return False
    locked.owner = owner
    locked.save(update_fields=["owner", "updated_by", "updated_at"])
    _forget_owner(previous, locked.owner_id)
    _audit(locked, "update", "assign", request)
    _notify_owner(locked, "أُسندت إليك خطة مدرسية")
    return True


def upload_file(plan: SchoolPlan, upload: File | None, request: HttpRequest) -> SchoolPlanFile:
    """نسخةٌ جديدة تعيد الخطةَ «بانتظار الاعتماد»؛ والسابقةُ المعتمدةُ تبقى معلَّمة."""
    if upload is None:
        raise SchoolPlanError("اختر ملف الخطة أولًا.")
    clean = screen_evidence(upload)
    # اسمُ الملف قد يحمل اسمَ شخص: يُحفظ باسمٍ عشوائيٍّ بامتداده.
    suffix = PurePath(clean.name or "").suffix.lower()
    clean.name = f"{uuid.uuid4().hex}{suffix}"
    actor: CustomUser = request.user  # type: ignore[assignment]
    with transaction.atomic():
        locked = _locked(plan)
        last = SchoolPlanFile.all_objects.filter(plan=locked).aggregate(n=Max("version"))["n"]
        version = SchoolPlanFile.objects.create(
            school=locked.school,
            plan=locked,
            file=clean,
            version=(last or 0) + 1,
            uploader=actor,
        )
        locked.status = UPLOADED
        locked.reviewer = None
        locked.reviewed_at = None
        locked.return_reason = ""
        locked.save(
            update_fields=[
                "status",
                "reviewer",
                "reviewed_at",
                "return_reason",
                "updated_by",
                "updated_at",
            ]
        )
        _audit(locked, "create", "upload", request)
        url = reverse("school_plan_detail", args=[locked.pk])
        recipients = _approvers(locked, actor)
        transaction.on_commit(
            lambda: _notify(locked, recipients, "خطة مدرسية بانتظار الاعتماد", url)
        )
    return version


def _review_target(plan: SchoolPlan, seen_version: str, request: HttpRequest) -> SchoolPlan:
    """الصفُّ مقفلًا بعد إعادة فحص الصلاحية، وبعد التأكد أنّ المعتمِدَ رأى النسخةَ الأخيرة."""
    locked = _locked(plan)
    if not selectors.user_actions(request.user, locked).approve:  # type: ignore[arg-type]
        raise PermissionDenied
    latest = SchoolPlanFile.objects.filter(plan=locked).aggregate(n=Max("version"))["n"]
    if seen_version and seen_version != str(latest):
        raise SchoolPlanError("رُفعت نسخة أحدث؛ راجعها قبل القرار.")
    return locked


def _record_review(locked: SchoolPlan, status: str, reason: str, request: HttpRequest) -> None:
    locked.status = status
    locked.return_reason = reason
    locked.reviewer = request.user  # type: ignore[assignment]
    locked.reviewed_at = timezone.now()
    locked.save(
        update_fields=[
            "status",
            "return_reason",
            "reviewer",
            "reviewed_at",
            "updated_by",
            "updated_at",
        ]
    )


def _notify_owner(locked: SchoolPlan, title: str) -> None:
    owner = locked.owner
    if owner is not None:
        url = reverse("school_plans_mine")
        transaction.on_commit(lambda: _notify(locked, [owner], title, url))


@transaction.atomic
def approve(plan: SchoolPlan, seen_version: str, request: HttpRequest) -> bool:
    """«بانتظار الاعتماد» ← «معتمدة». المكرّرُ بلا أثرٍ ثانٍ (يعيد False)."""
    locked = _review_target(plan, seen_version, request)
    if locked.status == APPROVED:
        return False
    if locked.status != UPLOADED:
        raise SchoolPlanError("لا تُعتمد إلا خطة بانتظار الاعتماد.")
    latest = SchoolPlanFile.objects.filter(plan=locked).order_by("-version").defer("file").first()
    if latest is None:
        raise SchoolPlanError("لا ملف لهذه الخطة.")
    SchoolPlanFile.objects.filter(pk=latest.pk).update(is_approved=True, updated_at=timezone.now())
    _record_review(locked, APPROVED, "", request)
    _audit(locked, "update", "approve", request)
    _notify_owner(locked, "اعتُمدت خطتك")
    return True


@transaction.atomic
def return_for_changes(
    plan: SchoolPlan, reason: str, seen_version: str, request: HttpRequest
) -> None:
    """«بانتظار الاعتماد» ← «مُعادة للتعديل» بسببٍ إلزاميّ."""
    reason = reason.strip()
    if not reason:
        raise SchoolPlanError("سبب الإعادة إلزامي.")
    if len(reason) > RETURN_REASON_MAX:
        raise SchoolPlanError(f"سبب الإعادة أطول من {RETURN_REASON_MAX} حرف.")
    locked = _review_target(plan, seen_version, request)
    if locked.status != UPLOADED:
        raise SchoolPlanError("لا تُعاد إلا خطة بانتظار الاعتماد.")
    _record_review(locked, RETURNED, reason, request)
    _audit(locked, "update", "return", request)
    _notify_owner(locked, "أُعيدت خطتك للتعديل")
