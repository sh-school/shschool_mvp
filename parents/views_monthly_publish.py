"""اعتمادُ «التقرير الشهري» ومعاينتُه وملفُّ روابطه (W-20261129-004) — لمسؤول التقرير والمطوّر."""

from __future__ import annotations

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST, require_safe

from core.audit_export import log_export
from core.export_utils import excel_to_response, generate_export_filename
from core.models import School

from . import monthly_selectors as selectors
from . import monthly_services as services
from .models import MonthlyReportCycle
from .monthly_pdf import report_html
from .report_export import build_links_workbook


def _officer_cycle(request: HttpRequest, cycle_id: UUID) -> MonthlyReportCycle:
    school: School | None = getattr(request, "school", None)
    if school is None or not selectors.is_officer(request.user, school):
        raise PermissionDenied
    return selectors.cycle_or_404(school, cycle_id)


@login_required
@require_safe
def review(request: HttpRequest, cycle_id: UUID) -> HttpResponse:
    """النواقصُ والمعاينةُ والاعتمادُ وحالةُ التوليد — بعد الإغلاق."""
    cycle = _officer_cycle(request, cycle_id)
    if cycle.is_open:
        messages.error(request, "أغلق الدورة قبل الاعتماد.")
        return redirect("monthly_report_manage")
    return render(
        request,
        "parents/monthly/review.html",
        {
            "cycle": cycle,
            "missing": selectors.missing_loads(cycle.school, cycle),
            "students": [report for report, _student in selectors.student_reports(cycle)],
        },
    )


@login_required
@require_safe
def preview(request: HttpRequest, cycle_id: UUID) -> HttpResponse:
    """معاينةُ تقرير طالبٍ كما سيُطبع (HTML من قالب PDF نفسِه)."""
    cycle = _officer_cycle(request, cycle_id)
    if cycle.is_open:
        raise PermissionDenied
    report = selectors.student_report_or_404(cycle, request.GET.get("student", ""))
    response = HttpResponse(report_html(cycle, report, request))
    response["Cache-Control"] = "no-store, private"
    return response


@login_required
@require_POST
def approve(request: HttpRequest, cycle_id: UUID) -> HttpResponse:
    cycle = _officer_cycle(request, cycle_id)
    try:
        services.approve_cycle(cycle, request.user, request.POST.get("ack_missing") == "1")
        messages.success(request, "اعتمدت الدورة، ويجري توليد التقارير في الخلفية.")
    except services.MonthlyReportError as exc:
        messages.error(request, str(exc))
    return redirect("monthly_report_review", cycle_id=cycle.pk)


@login_required
@require_POST
def links_xlsx(request: HttpRequest, cycle_id: UUID) -> HttpResponse:
    cycle = _officer_cycle(request, cycle_id)
    batch = cycle.batch
    if batch is None or cycle.generated_at is None:
        raise Http404

    def url_for(token: str) -> str:
        return request.build_absolute_uri(reverse("parent_report_open", args=[token]))

    workbook, rows = build_links_workbook(batch, url_for)
    log_export(request, "parents.monthly_links_xlsx", rows=rows, object_id=str(batch.pk))
    response: HttpResponse = excel_to_response(
        workbook, generate_export_filename("parents", "report_links", "xlsx"), cycle.school
    )
    response["Cache-Control"] = "no-store, private"
    return response
