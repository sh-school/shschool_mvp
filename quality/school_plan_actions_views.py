"""مساراتُ «إجراءات الخطة»: استيرادُ Excel وتنزيلُ القالب (W-20261210-001).

من يرفع ملفَّ الخطة (مديرُها أو صاحبُها) هو من يستورد وينزّل القالب؛ والبوّابةُ (خطةُ التحصيل
الأكاديمي) قبل الصلاحية، وخارجَها 404.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.audit_export import log_export
from core.audit_repr import masked_repr
from core.models import CustomUser
from reports.services import ExcelService

from . import school_plan_action_followup_services as followup
from . import school_plan_action_status as status
from . import school_plan_actions_selectors as actions_selectors
from . import school_plan_actions_services as services
from . import school_plans_selectors as selectors
from .school_plan_actions_models import MONTH_STATUS, NOTE_MAX
from .school_plan_timing import month_label
from .school_plans_catalog import is_content_pilot
from .school_plans_models import SchoolPlan


def _gated_plan(request: HttpRequest, pk: uuid.UUID) -> SchoolPlan:
    school = request.school  # type: ignore[attr-defined]
    plan, actions = selectors.plan_for_user(school, request.user, pk)  # type: ignore[arg-type]
    if not is_content_pilot(plan.code):
        raise Http404
    if not actions.upload:
        raise PermissionDenied
    return plan


@login_required
@require_POST
def school_plan_actions_import(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    plan = _gated_plan(request, pk)
    upload = request.FILES.get("file")
    try:
        if upload is None:
            raise services.ActionsImportError(["لم يُرفع ملف"])
        result = services.import_actions(plan, request.user, upload, request)  # type: ignore[arg-type]
        messages.success(
            request,
            f"استُورد الجدول: {result.created} جديد، {result.updated} معدَّل، "
            f"{result.restored} مستعاد، {result.removed} محذوف.",
        )
    except services.ActionsImportError as exc:
        messages.error(request, "رُفض الملف كلُّه، ولم يتغيّر شيء: " + " | ".join(exc.errors))
    return redirect("school_plan_detail", plan.pk)


def _owned_plan(request: HttpRequest, pk: uuid.UUID) -> SchoolPlan:
    """البوّابةُ (404) ثم صاحبُ الخطة وحده (403)؛ لا يُعاد استعمال `_gated_plan` فهي تقبل المدير."""
    school = request.school  # type: ignore[attr-defined]
    plan, _actions = selectors.plan_for_user(school, request.user, pk)  # type: ignore[arg-type]
    try:
        followup.check_owner(plan, request.user)  # type: ignore[arg-type]
    except followup.FollowupError:
        raise Http404 from None
    return plan


def _followup_url(plan: SchoolPlan, month: date, page: str) -> str:
    query = {"month": month.strftime("%Y-%m"), **({"page": page} if page else {})}
    return f"{reverse('school_plan_actions_followup', args=[plan.pk])}?{urlencode(query)}"


def _entries(post: Any) -> followup.Entries:
    """status_<id> وnote_<id> ← {id: (الحالة، الملاحظة)} دون أيّ ثقةٍ بالمعرّف."""
    return {
        key[7:]: (post[key], post.get("note_" + key[7:], ""))
        for key in post
        if key.startswith("status_")
    }


@login_required
@require_http_methods(["GET", "POST"])
def school_plan_actions_followup(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    plan = _owned_plan(request, pk)
    current = status.current_month()
    raw, page = request.GET.get("month", ""), request.GET.get("page", "")
    month = followup.parse_month(raw) if raw else status.default_month(plan.academic_year, current)
    allowed = status.selectable_months(plan.academic_year, current)
    if raw and month not in allowed:
        messages.error(request, "الشهر خارج الأشهر المتاحة للتسجيل")
        return redirect("school_plan_actions_followup", plan.pk)
    if request.method == "POST" and month is not None:
        try:
            user: CustomUser = request.user  # type: ignore[assignment]
            changed = followup.record_month(plan, user, month, _entries(request.POST), request)
            messages.success(request, f"حُفظت متابعة {month_label(month)}: {changed} تغيير")
        except followup.FollowupError as exc:
            messages.error(request, str(exc))
        return redirect(_followup_url(plan, month, page))
    context = {
        "plan": plan,
        "month": month,
        "months": [{"date": m, "label": month_label(m)} for m in allowed],
        "statuses": MONTH_STATUS,
        "note_max": NOTE_MAX,
        "page_query": f"month={month:%Y-%m}" if month else "",
        **(actions_selectors.followup_page(plan, month, page) if month else {"slots": []}),
    }
    return render(request, "quality/school_plan_actions_followup.html", context)


@login_required
@require_GET
def school_plan_actions_board(request: HttpRequest) -> HttpResponse:
    """لوحةُ «متأخر» و«يستحق هذا الشهر» لمن يدير قسمًا (بحسب القسم)، وغيرُه 403."""
    sections = selectors.managed_sections(request.user)  # type: ignore[arg-type]
    if not sections:
        raise PermissionDenied
    context = actions_selectors.followup_board(request.school, sections)  # type: ignore[attr-defined]
    return render(request, "quality/school_plan_actions_board.html", context)


@login_required
@require_GET
def school_plan_actions_template(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    plan = _gated_plan(request, pk)
    wb = services.build_template(plan)
    # قالبٌ فارغ بلا صفوف ولا بيانات شخصية؛ يُسجَّل توليدُه أثرًا
    log_export(
        request,
        "quality.school_plan_actions_template",
        rows=None,
        object_id=str(plan.pk),
        object_repr=masked_repr(plan),
    )
    return ExcelService.to_response(wb, services.TEMPLATE_NAME, plan.school)
