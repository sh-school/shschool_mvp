"""لوحاتُ الإنجاز والتذكير في «التقرير الشهري» (W-20261129-006)."""

from __future__ import annotations

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST, require_safe

from . import monthly_dashboard
from . import monthly_selectors as selectors
from . import monthly_services as services
from .views_monthly import _school


@login_required
@require_safe
def progress(request: HttpRequest, cycle_id: UUID) -> HttpResponse:
    """المسؤولُ يرى كلَّ الأقسام، والمنسّقُ قسمَه وحدَه قراءةً فقط."""
    school = _school(request)
    cycle = selectors.cycle_or_404(school, cycle_id)
    board = monthly_dashboard.dashboard(cycle, request.user, request.GET.get("department", ""))
    return render(
        request,
        "parents/monthly/progress.html",
        {"cycle": cycle, "board": board, "cycles": selectors.cycles(school)},
    )


@login_required
@require_POST
def remind(request: HttpRequest, cycle_id: UUID) -> HttpResponse:
    cycle = selectors.cycle_or_404(_school(request), cycle_id)
    try:
        count = services.send_reminders(cycle, request.user, request.POST.get("user", ""))
        messages.success(request, f"عدد من أُرسل إليهم التذكير: {count}.")
    except services.MonthlyReportError as exc:
        messages.error(request, str(exc))
    return redirect("monthly_report_progress", cycle_id=cycle.pk)
