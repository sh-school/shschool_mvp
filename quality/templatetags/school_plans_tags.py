"""فلترُ رابط «خططي» في قائمة المستخدم (W-20261204-004)."""

from __future__ import annotations

from typing import Any

from django import template

from quality.ministry_followups_selectors import has_pending_recommendations
from quality.school_plans_selectors import has_plan_work_this_year

register = template.Library()


@register.filter
def has_ministry_recommendations(user: Any) -> bool:
    """رابطُ «توصياتي الوزارية»: لمن له توصيةٌ غيرُ منفّذة (W-20261204-005)."""
    return bool(user and user.is_authenticated) and has_pending_recommendations(user)


@register.filter
def owns_school_plan(user: Any) -> bool:
    """رابطُ «خططي»: لصاحب خطةٍ أو منفّذٍ مربوطٍ بإجراءٍ (W-20261210-002)."""
    return bool(user and user.is_authenticated) and has_plan_work_this_year(user)
