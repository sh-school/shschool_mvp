"""قراءةُ جدول إجراءات الخطة لصفحة التفاصيل (W-20261210-001) — عددُ الاستعلامات ثابتٌ لا يزيد بالصفوف."""

from __future__ import annotations

from datetime import date
from typing import Any

from django.db.models import Prefetch

from .school_plan_actions_models import SchoolPlanAction, SchoolPlanActionMonth
from .school_plan_timing import month_label, year_months
from .school_plans_catalog import is_content_pilot
from .school_plans_models import SchoolPlan


def action_table(plan: SchoolPlan) -> dict[str, Any] | None:
    """سياقُ الجدول لخطط البوّابة وحدَها (وإلا None): أعمدةُ الأشهر العشرة وصفوفٌ بخاناتها."""
    if not is_content_pilot(plan.code):
        return None
    columns: list[date] = year_months(plan.academic_year)
    months = Prefetch(
        "months",
        queryset=SchoolPlanActionMonth.objects.filter(school=plan.school_id),
        to_attr="live_months",
    )
    actions = (
        SchoolPlanAction.objects.filter(plan=plan, school=plan.school_id)
        .select_related("executor_user")
        .prefetch_related(months)
        .order_by("row_order")
    )
    rows: list[dict[str, Any]] = []
    previous = ("", "")
    for action in actions:
        by_month = {m.month: m for m in action.live_months}  # type: ignore[attr-defined]
        goal = (action.goal_seq, action.goal_text)
        rows.append(
            {
                "action": action,
                "show_goal": goal != previous,
                "executor": action.executor_user.full_name
                if action.executor_user
                else action.executor_text,
                "cells": [by_month.get(month) for month in columns],
            }
        )
        previous = goal
    return {
        "columns": [{"date": month, "label": month_label(month)} for month in columns],
        "rows": rows,
    }
