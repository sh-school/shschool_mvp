"""شاشاتُ الخطط المدرسية — القراءةُ في selectors والكتابةُ في services.

اللوحةُ وإسنادُ الصاحب والاعتمادُ والإعادةُ لحامل `quality.school_plans_manage` ثمّ تُقصر على قسمه؛
وصاحبُ الخطة (أيًّا كان دوره) يرى خطته ويرفع لها وينزّل نسخها؛ وغيرُهم 403.
"""

from __future__ import annotations

import uuid
from pathlib import PurePath

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from core.academic_calendar import academic_year_for_school
from core.capabilities import capability_required

from . import school_plan_actions_selectors as actions_selectors
from . import school_plans_selectors as selectors
from . import school_plans_services as services
from .school_plans_models import RETURN_REASON_MAX, SchoolPlan

MANAGE = "quality.school_plans_manage"


def _back(request: HttpRequest, plan: SchoolPlan) -> HttpResponse:
    """العودةُ إلى الشاشة التي أُرسل منها النموذج — قيمٌ معلومةٌ فقط لا رابطٌ من المستخدم."""
    back = request.POST.get("back", "")
    if back == "board":
        return redirect(f"{reverse('school_plans_board')}?year={plan.academic_year}")
    if back == "mine":
        return redirect("school_plans_mine")
    return redirect("school_plan_detail", plan.pk)


@login_required
@capability_required(MANAGE)
@require_GET
def school_plans_board(request: HttpRequest) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    sections = selectors.managed_sections(request.user)  # type: ignore[arg-type]
    if not sections:
        raise PermissionDenied
    current = academic_year_for_school(school)
    years = selectors.year_choices(school, current)
    year = request.GET.get("year", "")
    if year not in years:
        year = current
    # صفوفُ العام الجاري وحدَه تُنشأ؛ الأعوامُ السابقةُ سجلٌّ كما هو.
    if year == current:
        services.ensure_year_plans(school, year)
    context = selectors.board_context(school, request.user, year, sections)  # type: ignore[arg-type]
    context.update(year=year, years=years, reason_max=RETURN_REASON_MAX, back="board")
    return render(request, "quality/school_plans_board.html", context)


@login_required
@capability_required(MANAGE)
@require_GET
def school_plans_by_title(request: HttpRequest) -> HttpResponse:
    """بحثٌ بالمسمّى الوظيفي في أربعة مصادر؛ الخططُ المدرسيةُ مقصورةٌ على أقسام المستخدم."""
    sections = selectors.managed_sections(request.user)  # type: ignore[arg-type]
    if not sections:
        raise PermissionDenied
    school = request.school  # type: ignore[attr-defined]
    q = request.GET.get("q", "")
    context = actions_selectors.title_search_page(school, request.user, sections, q)  # type: ignore[arg-type]
    return render(request, "quality/school_plans_by_title.html", context)


@login_required
@require_GET
def school_plans_mine(request: HttpRequest) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    context = selectors.mine_context(school, request.user)  # type: ignore[arg-type]
    context["back"] = "mine"
    context["executor"] = actions_selectors.executor_actions(school, request.user)  # type: ignore[arg-type]
    return render(request, "quality/school_plans_mine.html", context)


@login_required
@require_GET
def school_plan_detail(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    plan, actions = selectors.plan_for_user(school, request.user, pk)  # type: ignore[arg-type]
    files = list(selectors.versions(plan))
    context = {
        "plan": plan,
        "actions": actions,
        "action_table": actions_selectors.action_table(plan, request.user),  # type: ignore[arg-type]
        "files": files,
        "last_version": files[0].version if files else None,
        "staff": selectors.staff_choices(school) if actions.manage else [],
        "reason_max": RETURN_REASON_MAX,
        "back": "detail",
    }
    return render(request, "quality/school_plan_detail.html", context)


@login_required
@capability_required(MANAGE)
@require_POST
def school_plan_assign(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    plan, actions = selectors.plan_for_user(school, request.user, pk)  # type: ignore[arg-type]
    if not actions.manage:
        raise PermissionDenied
    try:
        if services.assign_owner(plan, request.POST.get("owner", ""), request):
            messages.success(request, "حُفظ صاحب الخطة.")
    except services.SchoolPlanError as exc:
        messages.error(request, str(exc))
    return _back(request, plan)


@login_required
@require_POST
def school_plan_upload(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    plan, actions = selectors.plan_for_user(school, request.user, pk)  # type: ignore[arg-type]
    if not actions.upload:
        raise PermissionDenied
    try:
        services.upload_file(plan, request.FILES.get("file"), request)
        messages.success(request, "رُفع الملف، والخطة بانتظار الاعتماد.")
    except services.SchoolPlanError as exc:
        messages.error(request, str(exc))
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    return _back(request, plan)


@login_required
@capability_required(MANAGE)
@require_POST
def school_plan_approve(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    plan, actions = selectors.plan_for_user(school, request.user, pk)  # type: ignore[arg-type]
    if not actions.approve:
        raise PermissionDenied
    try:
        if services.approve(plan, request.POST.get("version", ""), request):
            messages.success(request, "اعتُمدت الخطة.")
    except services.SchoolPlanError as exc:
        messages.error(request, str(exc))
    return _back(request, plan)


@login_required
@capability_required(MANAGE)
@require_POST
def school_plan_return(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    plan, actions = selectors.plan_for_user(school, request.user, pk)  # type: ignore[arg-type]
    if not actions.approve:
        raise PermissionDenied
    try:
        services.return_for_changes(
            plan, request.POST.get("reason", ""), request.POST.get("version", ""), request
        )
        messages.success(request, "أُعيدت الخطة للتعديل.")
    except services.SchoolPlanError as exc:
        messages.error(request, str(exc))
    return _back(request, plan)


@login_required
@require_GET
def school_plan_download(request: HttpRequest, pk: uuid.UUID, file_pk: uuid.UUID) -> FileResponse:
    """التنزيلُ عبر هذا العرض وحدَه بعد فحص الصلاحية — لا رابطَ وسائطٍ مباشر."""
    school = request.school  # type: ignore[attr-defined]
    plan, _actions = selectors.plan_for_user(school, request.user, pk)  # type: ignore[arg-type]
    version = selectors.version_for_download(plan, file_pk)
    name = f"{plan.code}-{plan.academic_year}-v{version.version}"
    suffix = PurePath(version.file.name or "").suffix
    services.log_download(plan, request)
    return FileResponse(version.file.open("rb"), as_attachment=True, filename=name + suffix)
