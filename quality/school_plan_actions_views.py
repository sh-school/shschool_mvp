"""مساراتُ «إجراءات الخطة»: استيرادُ Excel وتنزيلُ القالب (W-20261210-001).

من يرفع ملفَّ الخطة (مديرُها أو صاحبُها) هو من يستورد وينزّل القالب؛ والبوّابةُ (خطةُ التحصيل
الأكاديمي) قبل الصلاحية، وخارجَها 404.
"""

from __future__ import annotations

import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.views.decorators.http import require_GET, require_POST

from core.audit_export import log_export
from core.audit_repr import masked_repr
from reports.services import ExcelService

from . import school_plan_actions_services as services
from . import school_plans_selectors as selectors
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
