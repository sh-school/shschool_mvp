"""قراءةُ إجراءات الخطة: جدولُ التفاصيل و«إجراءاتي» ونموذجُ المتابعة واللوحة (W-20261210-001/002).

عددُ الاستعلامات في كلٍّ منها ثابتٌ لا يزيد بالصفوف.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any

from django.core.paginator import Paginator
from django.db.models import Prefetch, QuerySet

from core.academic_calendar import academic_year_for_school
from core.capabilities import has_capability
from core.models import CustomUser, School

from .school_plan_action_status import DUE, LATE, classify, current_month, first_month
from .school_plan_actions_models import SchoolPlanAction, SchoolPlanActionMonth
from .school_plan_timing import month_label, year_months
from .school_plans_catalog import BY_CODE, PLAN_CONTENT_PILOT_CODES, is_content_pilot
from .school_plans_models import SchoolPlan

#: حدُّ خانات الشهر الذي يُقسَّم بعده النموذج صفحاتٍ، وحجمُ الصفحة (حدُّ Django للحقول 1000).
PAGINATE_OVER = 400
PAGE_SIZE = 200


def _columns(columns: list[date]) -> list[dict[str, Any]]:
    return [{"date": month, "label": month_label(month)} for month in columns]


def _live_months() -> Prefetch:
    return Prefetch(
        "months",
        queryset=SchoolPlanActionMonth.objects.all(),
        to_attr="live_months",
    )


def _cells(action: SchoolPlanAction, columns: list[date], current: date) -> list[dict[str, Any]]:
    """خانةُ كلّ شهر: الصفُّ (أو None خارج التوقيت) وهل هي متأخرة بشهر إدخال الإجراء."""
    first = first_month(action.created_at)
    by_month = {m.month: m for m in action.live_months}  # type: ignore[attr-defined]
    out: list[dict[str, Any]] = []
    for month in columns:
        slot = by_month.get(month)
        late = slot is not None and classify(month, slot.status, first, current) == LATE
        out.append({"slot": slot, "late": late})
    return out


def action_table(plan: SchoolPlan, user: CustomUser | None = None) -> dict[str, Any] | None:
    """سياقُ الجدول لخطط البوّابة وحدَها (وإلا None): أعمدةُ الأشهر العشرة وصفوفٌ بخاناتها."""
    if not is_content_pilot(plan.code):
        return None
    columns: list[date] = year_months(plan.academic_year)
    current = current_month()
    actions = (
        SchoolPlanAction.objects.filter(plan=plan, school=plan.school_id)
        .select_related("executor_user")
        .prefetch_related(_live_months())
        .order_by("row_order")
    )
    rows: list[dict[str, Any]] = []
    previous = ("", "")
    for action in actions:
        goal = (action.goal_seq, action.goal_text)
        rows.append(
            {
                "action": action,
                "show_goal": goal != previous,
                "executor": action.executor_user.full_name
                if action.executor_user
                else action.executor_text,
                "cells": _cells(action, columns, current),
            }
        )
        previous = goal
    return {
        "columns": _columns(columns),
        "rows": rows,
        "is_owner": user is not None and plan.owner_id == user.pk,
    }


def pilot_actions(
    school: School, year: str, codes: Iterable[str] | None = None
) -> QuerySet[SchoolPlanAction]:
    """إجراءاتُ خطط البوّابة الحيّة لمدرسةٍ وعام (المحذوفُ يخفيه المدير الافتراضي).

    الشروطُ مشتركةٌ بين «إجراءاتي» والبحث بالمسمّى؛ و`codes` يحصر الخطط بقسمٍ (وإلا كلُّ خطط البوّابة).
    """
    return SchoolPlanAction.objects.filter(
        school=school,
        plan__school=school,
        plan__academic_year=year,
        plan__code__in=PLAN_CONTENT_PILOT_CODES if codes is None else list(codes),
        plan__is_deleted=False,
    )


def month_summary(
    action: SchoolPlanAction, current: date
) -> tuple[SchoolPlanActionMonth | None, int]:
    """خانةُ الشهر الجاري (أو None) وعددُ الأشهر المتأخرة للإجراء — من الأشهر الحيّة المجلوبة مسبقًا."""
    first = first_month(action.created_at)
    slots = action.live_months  # type: ignore[attr-defined]
    late = sum(1 for m in slots if classify(m.month, m.status, first, current) == LATE)
    return next((m for m in slots if m.month == current), None), late


def title_search_page(
    school: School, user: CustomUser, sections: tuple[str, ...], q: str
) -> dict[str, Any]:
    """سياقُ صفحة «بحث بالمسمى»: القراءةُ كلُّها هنا دفعةً واحدة، وصلاحيتا الروابط تُفحصان مرّةً."""
    from . import job_title_search  # استيرادٌ متأخّر: الوحدةُ تستورد هذه الوحدة

    context = job_title_search.search_page(school, sections, q)
    context["can_procedure"] = has_capability(user, "quality.access")
    context["can_mapping"] = has_capability(user, "quality.manage")
    return context


def executor_actions(school: School, user: CustomUser) -> dict[str, Any]:
    """إجراءاتُ المنفّذ المربوط في خطط البوّابة للعام الجاري (قراءةٌ فقط)."""
    year = academic_year_for_school(school)
    columns = year_months(year)
    current = current_month()
    actions = (
        pilot_actions(school, year)
        .filter(executor_user=user)
        .select_related("plan")
        .prefetch_related(_live_months())
        .order_by("plan__code", "row_order")
    )
    rows = [{"action": a, "cells": _cells(a, columns, current)} for a in actions]
    return {"columns": _columns(columns), "rows": rows}


def followup_slots(plan: SchoolPlan, month: date) -> list[SchoolPlanActionMonth]:
    """خاناتُ الشهر الحيّة (لا خانةَ إجراءٍ محذوف) بترتيب الصفوف."""
    return list(
        SchoolPlanActionMonth.objects.filter(
            school=plan.school_id, action__plan=plan, action__is_deleted=False, month=month
        )
        .select_related("action", "action__executor_user")
        .order_by("action__row_order")
    )


def followup_page(plan: SchoolPlan, month: date, page_raw: str) -> dict[str, Any]:
    """صفوفُ نموذج المتابعة؛ فوق 400 خانةٍ تُقسَّم صفحاتٍ من 200 لكلٍّ نموذجُها."""
    slots = followup_slots(plan, month)
    if len(slots) <= PAGINATE_OVER:
        return {"slots": slots, "page": None}
    page = Paginator(slots, PAGE_SIZE).get_page(page_raw)
    return {"slots": list(page.object_list), "page": page}


def _board_row(slot: SchoolPlanActionMonth, kind: str) -> dict[str, Any]:
    action = slot.action
    return {
        "plan": action.plan,
        "action": action,
        "executor": action.executor_user.full_name
        if action.executor_user
        else action.executor_text,
        "cell": {"slot": slot, "late": kind == LATE},
        "month_label": month_label(slot.month),
    }


def followup_board(school: School, sections: tuple[str, ...]) -> dict[str, Any]:
    """لوحةُ «متأخر» و«يستحق هذا الشهر» لخطط البوّابة في أقسام المستخدم المُدارة."""
    year = academic_year_for_school(school)
    current = current_month()
    codes = [c for c in PLAN_CONTENT_PILOT_CODES if BY_CODE[c].section in sections]
    slots = (
        SchoolPlanActionMonth.objects.filter(
            school=school,
            month__lte=current,
            status__in=("", "not_done"),
            action__is_deleted=False,
            action__plan__is_deleted=False,
            action__plan__school=school,
            action__plan__academic_year=year,
            action__plan__code__in=codes,
        )
        .select_related("action", "action__plan", "action__executor_user")
        .order_by("month", "action__plan__code", "action__row_order")
    )
    late: list[dict[str, Any]] = []
    due: list[dict[str, Any]] = []
    for slot in slots:
        kind = classify(slot.month, slot.status, first_month(slot.action.created_at), current)
        if kind == LATE:
            late.append(_board_row(slot, kind))
        elif kind == DUE:
            due.append(_board_row(slot, kind))
    return {
        "late_count": len(late),
        "due_count": len(due),
        "sections": [
            {"title": "متأخر", "empty": "لا إجراءات متأخرة", "rows": late},
            {"title": "يستحق هذا الشهر", "empty": "لا إجراءات مستحقة هذا الشهر", "rows": due},
        ],
    }
