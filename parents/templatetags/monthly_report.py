"""بطاقةُ «التقرير الشهري» على الرئيسيّة (W-20261129-003)."""

from __future__ import annotations

from typing import Any

from django import template

from parents import monthly_selectors as selectors

register = template.Library()


@register.inclusion_tag("parents/monthly/_card.html", takes_context=True)
def monthly_report_card(context: Any) -> dict[str, Any]:
    request = context.get("request")
    school = getattr(request, "school", None)
    if request is None or school is None or not request.user.is_authenticated:
        return {}
    user = request.user
    cycle = selectors.open_cycle(school)
    officer = selectors.is_officer(user, school)
    # اللوحةُ للدورة المفتوحة، وإلا لآخر دورةٍ مغلقة للاطلاع.
    board = cycle
    if board is None and (officer or user.get_role() == "coordinator"):
        board = next(iter(selectors.cycles(school)), None)
    return {
        "cycle": cycle,
        "loads": selectors.teacher_loads(school, [user.pk], cycle) if cycle else [],
        "officer": officer,
        "coordinator": bool(board and selectors.coordinator_teacher_ids(user)),
        "board": board,
    }


@register.filter
def can_grant_monthly_report(user: Any) -> bool:
    """أيظهر لهذا المستخدم رابطُ منح «مسؤول التقرير الشهري» في القائمة؟"""
    return selectors.can_grant_officer(user)
