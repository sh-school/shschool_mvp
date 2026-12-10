"""قراءاتُ الخطط المدرسية وصلاحياتُها — كلُّ استعلامٍ مقيّدٌ بالمدرسة.

القسمُ يُشتقّ من قدرتَي المتابعة القائمتين (الأكاديميّةُ للمدير والنائب الأكاديميّ، والإداريّةُ للمدير
والنائب الإداريّ) فوق بوّابة `quality.school_plans_manage`، وخطتا النائبين تعتمدهما قدرةُ القيادة
العليا (المديرُ وحدَه).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db.models import Max, Q, QuerySet
from django.shortcuts import get_object_or_404

from core.academic_calendar import academic_year_for_school
from core.capabilities import has_capability
from core.models import CustomUser, School
from core.models.access import ALL_STAFF_ROLES

from .school_plans_catalog import (
    ACADEMIC,
    ADMINISTRATIVE,
    DEPARTMENT_CODE,
    ORDER,
    PLAN_CONTENT_PILOT_CODES,
    SECTION_TITLES,
    VICE_PLAN_ROLES,
)
from .school_plans_models import (
    APPROVED,
    NOT_UPLOADED,
    RETURNED,
    UPLOADED,
    SchoolPlan,
    SchoolPlanFile,
)

MANAGE = "quality.school_plans_manage"
SECTION_CAPABILITY: dict[str, str] = {
    ACADEMIC: "quality.academic_followup",
    ADMINISTRATIVE: "quality.supervisor_followup",
}
SECTION_ROLE: dict[str, str] = {ACADEMIC: "vice_academic", ADMINISTRATIVE: "vice_admin"}
OWNER_CACHE_SECONDS = 600


def managed_sections(user: CustomUser) -> tuple[str, ...]:
    """أقسامُ الخطط التي يديرها المستخدم؛ فارغٌ لمن لا يدير."""
    if not has_capability(user, MANAGE):
        return ()
    return tuple(s for s, cap in SECTION_CAPABILITY.items() if has_capability(user, cap))


@dataclass(frozen=True)
class Actions:
    manage: bool
    upload: bool
    approve: bool
    view: bool


def actions_for(
    user: CustomUser, plan: SchoolPlan, sections: tuple[str, ...], is_head: bool
) -> Actions:
    """ما يجوز للمستخدم على الخطة. `is_head`: يحمل قدرةَ القيادة العليا (يُحسب مرّةً للصفحة)."""
    manage = plan.section in sections
    owner = plan.owner_id == user.pk
    approve = manage and not owner
    vice_role = VICE_PLAN_ROLES.get(plan.code)
    if vice_role is not None:
        # خطتا النائبين للمدير وحدَه، ولا يعتمد نائبٌ خطةَ منصبه ولو كُلِّف بأعباء المدير.
        approve = approve and is_head and user.get_role() != vice_role
    return Actions(manage=manage, upload=manage or owner, approve=approve, view=manage or owner)


def is_principal_level(user: CustomUser) -> bool:
    return has_capability(user, "quality.leadership_followup")


def user_actions(user: CustomUser, plan: SchoolPlan) -> Actions:
    return actions_for(user, plan, managed_sections(user), is_principal_level(user))


def plan_for_user(school: School, user: CustomUser, pk: uuid.UUID) -> tuple[SchoolPlan, Actions]:
    """الخطةُ لمن يراها (مديرُ قسمها أو صاحبُها) وإلا 403؛ وخطةُ مدرسةٍ أخرى 404."""
    plan = get_object_or_404(
        SchoolPlan.objects.select_related("department", "owner", "reviewer"),
        pk=pk,
        school=school,
    )
    actions = user_actions(user, plan)
    if not actions.view:
        raise PermissionDenied
    return plan, actions


def versions(plan: SchoolPlan) -> QuerySet[SchoolPlanFile]:
    return (
        SchoolPlanFile.objects.filter(plan=plan, school=plan.school_id)
        .select_related("uploader")
        .defer("file")
        .order_by("-version")
    )


def version_for_download(plan: SchoolPlan, file_pk: uuid.UUID) -> SchoolPlanFile:
    return get_object_or_404(SchoolPlanFile, pk=file_pk, plan=plan, school=plan.school_id)


def staff_choices(school: School) -> list[tuple[Any, str]]:
    """موظّفو المدرسة النشطون (بأدوار الطاقم)."""
    return list(staff_queryset(school).order_by("full_name").values_list("pk", "full_name"))


def staff_queryset(school: School, roles: tuple[str, ...] = ()) -> QuerySet[CustomUser]:
    """من له عضويةٌ فعّالة في المدرسة بأحد الأدوار — شروطُ العضوية في `filter` واحدٍ لتخصّ العضويةَ نفسَها.

    فموظّفٌ هو أيضًا وليُّ أمرٍ لا يسقط، ودورٌ في مدرسةٍ أخرى لا يُحتسب.
    """
    return CustomUser.objects.filter(
        is_active=True,
        memberships__school=school,
        memberships__is_active=True,
        memberships__role__name__in=roles or tuple(ALL_STAFF_ROLES),
    ).distinct()


def year_choices(school: School, current: str) -> list[str]:
    stored = SchoolPlan.objects.filter(school=school).values_list("academic_year", flat=True)
    return sorted({current, *stored.distinct()}, reverse=True)


def _listed(school: School) -> QuerySet[SchoolPlan]:
    """الخططُ الظاهرة: قسمٌ معطَّلٌ تبقى خطتُه إن كان لها ملف."""
    return (
        SchoolPlan.objects.filter(school=school)
        .select_related("department", "owner")
        .annotate(last_upload=Max("files__uploaded_at"), last_version=Max("files__version"))
        .filter(
            Q(department__isnull=True)
            | Q(department__is_active=True)
            | Q(last_version__isnull=False)
        )
    )


def _sort_key(plan: SchoolPlan) -> tuple[int, int, str]:
    department = plan.department
    if department is None:
        return (ORDER[plan.code], 0, "")
    return (ORDER[plan.code], department.sort_order, department.name)


def _row(
    user: CustomUser, plan: SchoolPlan, sections: tuple[str, ...], is_head: bool
) -> dict[str, Any]:
    return {
        "plan": plan,
        "actions": actions_for(user, plan, sections, is_head),
        "is_department": plan.code == DEPARTMENT_CODE,
        "last_upload": getattr(plan, "last_upload", None),
        "last_version": getattr(plan, "last_version", None),
    }


def board_context(
    school: School, user: CustomUser, year: str, sections: tuple[str, ...]
) -> dict[str, Any]:
    plans = sorted(
        (p for p in _listed(school).filter(academic_year=year) if p.section in sections),
        key=_sort_key,
    )
    is_head = is_principal_level(user)
    rows = [_row(user, plan, sections, is_head) for plan in plans]
    counts = dict.fromkeys((NOT_UPLOADED, UPLOADED, APPROVED, RETURNED), 0)
    for plan in plans:
        counts[plan.status] += 1
    return {
        "counts": counts,
        "sections": [
            {
                "title": SECTION_TITLES[section],
                "rows": [r for r in rows if r["plan"].section == section],
            }
            for section in sections
        ],
    }


def mine_context(school: School, user: CustomUser) -> dict[str, Any]:
    year = academic_year_for_school(school)
    sections = managed_sections(user)
    is_head = is_principal_level(user)
    plans = sorted(_listed(school).filter(academic_year=year, owner=user), key=_sort_key)
    return {"year": year, "rows": [_row(user, p, sections, is_head) for p in plans]}


def owner_cache_key(user_id: Any) -> str:
    return f"school_plans:owner:{user_id}"


def owns_plan_this_year(user: CustomUser) -> bool:
    """أأُسندت إليه خطةٌ في العام الجاري؟ — مخزّنٌ عشرَ دقائق ويُبطَل عند تغيير الصاحب."""
    key = owner_cache_key(user.pk)
    found = cache.get(key)
    if found is None:
        school = user.get_school()
        found = (
            bool(school)
            and SchoolPlan.objects.filter(
                school=school, academic_year=academic_year_for_school(school), owner=user
            ).exists()
        )
        cache.set(key, found, OWNER_CACHE_SECONDS)
    return bool(found)


def has_plan_work_this_year(user: CustomUser) -> bool:
    """أصاحبُ خطةٍ هو في العام الجاري، أو منفّذٌ مربوطٌ بإجراءٍ حيٍّ في خطة بوّابة؟ (W-20261210-002).

    استعلامُ exists واحدٌ بالمفتاح نفسه ومدّة التخزين نفسها، فيُبطله الإسنادُ والاستيرادُ معًا.
    """
    key = owner_cache_key(user.pk)
    found = cache.get(key)
    if found is None:
        school = user.get_school()
        found = (
            bool(school)
            and SchoolPlan.objects.filter(
                school=school, academic_year=academic_year_for_school(school)
            )
            .filter(
                Q(owner=user)
                | Q(
                    code__in=PLAN_CONTENT_PILOT_CODES,
                    action_rows__executor_user=user,
                    action_rows__is_deleted=False,
                )
            )
            .exists()
        )
        cache.set(key, found, OWNER_CACHE_SECONDS)
    return bool(found)
