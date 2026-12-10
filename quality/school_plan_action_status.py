"""تصنيفُ خانة الشهر «متأخر/يستحق» (W-20261210-002) — دوالُّ نقيّةٌ بلا قاعدة بيانات.

التأخّرُ يُحسب من شهر إدخال الإجراء (`created_at`): ما قبله لا يتأخر أبدًا، و«تم» و«مستمر» لا يتأخران.
"""

from __future__ import annotations

from datetime import date, datetime

from django.utils import timezone

from .school_plan_actions_models import NOT_DONE, NOT_RECORDED
from .school_plan_timing import year_months

LATE = "late"
DUE = "due"


def first_month(created_at: datetime) -> date:
    """اليومُ الأول من الشهر المحلّي لوقت الإدخال: «شهرُ الإدخال»."""
    local = timezone.localtime(created_at)
    return date(local.year, local.month, 1)


def current_month() -> date:
    """اليومُ الأول من الشهر الجاري محلّيًّا."""
    return timezone.localdate().replace(day=1)


def classify(month: date, status: str, first: date, current: date) -> str | None:
    """«late» أو «due» أو None لخانةٍ في `month`."""
    if month < current:
        if month >= first and status in (NOT_RECORDED, NOT_DONE):
            return LATE
        return None
    if month == current and status == NOT_RECORDED:
        return DUE
    return None


def selectable_months(academic_year: str, current: date) -> list[date]:
    """أشهرُ العام حتى الشهر الجاري (لا يُسجَّل شهرٌ مستقبلي)."""
    return [month for month in year_months(academic_year) if month <= current]


def default_month(academic_year: str, current: date) -> date | None:
    """الجاري إن كان من أشهر العام وإلا آخرُ شهرٍ ماضٍ منها (None قبل بدء العام)."""
    months = selectable_months(academic_year, current)
    return months[-1] if months else None
