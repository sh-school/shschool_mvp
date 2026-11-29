"""شاشاتُ «التقرير الشهري» (W-20261129-003). القراءةُ في monthly_selectors والكتابةُ في monthly_services."""

from __future__ import annotations

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from core.models import School

from . import monthly_selectors as selectors
from . import monthly_services as services
from .models import MonthlyReportCycle, MonthlyReportEntry


def _school(request: HttpRequest) -> School:
    school: School | None = getattr(request, "school", None)
    if school is None:
        raise PermissionDenied
    return school


def _officer_school(request: HttpRequest) -> School:
    school = _school(request)
    if not selectors.is_officer(request.user, school):
        raise PermissionDenied
    return school


def _own_sheet(
    request: HttpRequest, class_id: UUID, subject_id: UUID
) -> tuple[MonthlyReportCycle, selectors.Load]:
    """الدورةُ المفتوحةُ وحملُ المستخدم نفسِه — لا إدخالَ خارجهما."""
    school = _school(request)
    cycle = selectors.open_cycle(school)
    if cycle is None:
        raise PermissionDenied
    return cycle, selectors.own_load_or_404(school, request.user, class_id, subject_id, cycle)


@login_required
@require_http_methods(["GET", "POST"])
def manage(request: HttpRequest) -> HttpResponse:
    school = _officer_school(request)
    if request.method == "POST":
        try:
            services.create_cycle(
                school,
                request.POST.get("month", ""),
                request.POST.get("period_line", ""),
                request.POST.get("closes_at", ""),
                request.user,
            )
            messages.success(request, "فُتحت الدورة.")
            return redirect("monthly_report_manage")
        except services.MonthlyReportError as exc:
            messages.error(request, str(exc))
    return render(request, "parents/monthly/manage.html", {"cycles": selectors.cycles(school)})


@login_required
@require_POST
def close(request: HttpRequest, cycle_id: UUID) -> HttpResponse:
    cycle = selectors.cycle_or_404(_officer_school(request), cycle_id)
    services.close_cycle(cycle)
    messages.success(request, "أُغلقت الدورة.")
    return redirect("monthly_report_manage")


@login_required
@require_POST
def reopen(request: HttpRequest, cycle_id: UUID) -> HttpResponse:
    cycle = selectors.cycle_or_404(_officer_school(request), cycle_id)
    try:
        services.reopen_cycle(cycle, request.POST.get("closes_at", ""))
        messages.success(request, "أُعيد فتح الدورة.")
    except services.MonthlyReportError as exc:
        messages.error(request, str(exc))
    return redirect("monthly_report_manage")


@login_required
@require_safe
def progress(request: HttpRequest, cycle_id: UUID) -> HttpResponse:
    """متابعةُ الإنجاز: المسؤولُ يرى الجميع، والمنسّقُ معلّمي قسمه قراءةً فقط."""
    school = _school(request)
    officer = selectors.is_officer(request.user, school)
    teacher_ids = None if officer else selectors.coordinator_teacher_ids(request.user)
    if not officer and not teacher_ids:
        raise PermissionDenied
    cycle = selectors.cycle_or_404(school, cycle_id)
    return render(
        request,
        "parents/monthly/progress.html",
        {
            "cycle": cycle,
            "officer": officer,
            "loads": selectors.teacher_loads(school, teacher_ids, cycle),
        },
    )


@login_required
@require_POST
def remind(request: HttpRequest, cycle_id: UUID) -> HttpResponse:
    cycle = selectors.cycle_or_404(_officer_school(request), cycle_id)
    try:
        count = services.remind_incomplete(cycle)
        messages.success(request, f"أُرسل التذكير إلى {count} من المعلمين.")
    except services.MonthlyReportError as exc:
        messages.error(request, str(exc))
    return redirect("monthly_report_progress", cycle_id=cycle.pk)


@login_required
@require_safe
def mine(request: HttpRequest) -> HttpResponse:
    school = _school(request)
    cycle = selectors.open_cycle(school)
    loads = selectors.teacher_loads(school, [request.user.pk], cycle) if cycle else []
    return render(request, "parents/monthly/mine.html", {"cycle": cycle, "loads": loads})


@login_required
@require_safe
def sheet(request: HttpRequest, class_id: UUID, subject_id: UUID) -> HttpResponse:
    cycle, load = _own_sheet(request, class_id, subject_id)
    return render(
        request,
        "parents/monthly/sheet.html",
        {
            "cycle": cycle,
            "load": load,
            "title": f"{load.subject.name_ar} — {load.class_group}",
            "rows": selectors.entry_rows(cycle, load),
            "academic_choices": MonthlyReportEntry.ACADEMIC,
            "behavior_choices": MonthlyReportEntry.BEHAVIOR,
            "note_choices": MonthlyReportEntry.NOTES,
        },
    )


@login_required
@require_POST
def save(request: HttpRequest, class_id: UUID, subject_id: UUID) -> HttpResponse:
    cycle, load = _own_sheet(request, class_id, subject_id)
    try:
        services.save_row(
            cycle,
            load,
            request.POST.get("student", ""),
            request.POST.get("academic", ""),
            request.POST.get("behavior", ""),
            request.POST.getlist("notes"),
            request.user,
        )
    except services.MonthlyReportError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse({"ok": True})


@login_required
@require_POST
def fill(request: HttpRequest, class_id: UUID, subject_id: UUID) -> HttpResponse:
    cycle, load = _own_sheet(request, class_id, subject_id)
    try:
        count = services.fill_all(
            cycle,
            load,
            request.POST.get("academic", ""),
            request.POST.get("behavior", ""),
            request.POST.get("overwrite") == "1",
            request.user,
        )
        messages.success(request, f"عُبّئ {count} من السطور.")
    except services.MonthlyReportError as exc:
        messages.error(request, str(exc))
    return redirect("monthly_report_sheet", class_id=class_id, subject_id=subject_id)


@login_required
@require_http_methods(["GET", "POST"])
def officer_settings(request: HttpRequest) -> HttpResponse:
    """منحُ «مسؤول التقرير الشهري» وسحبُه — لمن يملك منحَ القدرات المفوَّضة."""
    school = _school(request)
    if not selectors.can_grant_officer(request.user):
        raise PermissionDenied
    if request.method == "POST":
        user = selectors.candidate_or_404(school, request.POST.get("user", ""))
        try:
            services.set_officer(
                user,
                request.user,
                request.POST.get("reason", ""),
                bool(request.POST.get("revoke")),
                request,
            )
            messages.success(request, "حُفظت الصلاحية.")
            return redirect("monthly_report_settings")
        except services.MonthlyReportError as exc:
            messages.error(request, str(exc))
    return render(
        request,
        "parents/monthly/settings.html",
        {
            "grants": selectors.officer_grants(school),
            "candidates": selectors.grant_candidates(school),
        },
    )
