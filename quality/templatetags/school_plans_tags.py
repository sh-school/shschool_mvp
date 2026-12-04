"""فلترُ رابط «خططي» في قائمة المستخدم (W-20261204-004)."""

from __future__ import annotations

from typing import Any

from django import template

from quality.school_plans_selectors import owns_plan_this_year

register = template.Library()


@register.filter
def owns_school_plan(user: Any) -> bool:
    return bool(user and user.is_authenticated) and owns_plan_this_year(user)
