"""شاشاتُ «متابعات الوزارة» — القراءةُ في selectors والكتابةُ في services.

اللوحةُ والإنشاءُ والتعديلُ والتفاصيلُ والحذفُ وتنزيلُ المرفقات لحامل
`quality.ministry_followups_manage` ثمّ تُقصر على قسمه؛ ومسؤولُ التوصية (أيًّا كان دوره) يرى
توصياتِه ويحدّثها وينزّل دليلَها وحدَها؛ وغيرُهم 403.
"""

from __future__ import annotations

import uuid
from pathlib import PurePath
from typing import Any

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from core.capabilities import capability_required

from . import ministry_followups_selectors as selectors
from . import ministry_followups_services as services
from .ministry_followups_catalog import SUBJECTS, SUPERVISION_CODE
from .ministry_followups_models import (
    FOLLOW_TYPES,
    RECOMMENDATION_STATUS,
    MinistryFollowUp,
)

MANAGE = "quality.ministry_followups_manage"


@login_required
@capability_required(MANAGE)
@require_GET
def ministry_followups_board(request: HttpRequest) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    context = selectors.board_context(
        school,
        request.user,  # type: ignore[arg-type]
        request.GET.dict(),
        selectors.current_year(school),
    )
    return render(request, "quality/ministry_followups_board.html", context)


def _form_context(
    request: HttpRequest,
    pk: uuid.UUID,
    followup: MinistryFollowUp | None,
    data: services.FormData | None = None,
) -> dict[str, Any]:
    """`data` ما أُرسل ورُفض (فلا يضيع)، وإلا فمن المتابعة المحفوظة."""
    school = request.school  # type: ignore[attr-defined]
    user: Any = request.user
    if data is None:
        recommendations = selectors.recommendations_of(followup) if followup else []
        data = services.stored_data(followup, recommendations)
    # مفتاحُ المسودة المحلّيّة: معرّفاتٌ بلا أسماء؛ و`version` يُسقط مسودةً أقدمَ من المحفوظ.
    new_key = f"ministry-followup:{user.pk}:new"
    return {
        "pk": pk,
        "followup": followup,
        "data": data,
        "entities": selectors.managed_entities(user),
        "subjects": SUBJECTS,
        "supervision": SUPERVISION_CODE,
        "types": FOLLOW_TYPES,
        "staff": selectors.staff_choices(school, [r.assignee for r in data.recommendations]),
        "draft_key": f"ministry-followup:{user.pk}:{pk}" if followup else new_key,
        "draft_version": followup.updated_at.isoformat() if followup else "none",
    }


@login_required
@capability_required(MANAGE)
@require_GET
def ministry_followup_new(request: HttpRequest) -> HttpResponse:
    if not selectors.managed_sections(request.user):  # type: ignore[arg-type]
        raise PermissionDenied
    context = _form_context(request, uuid.uuid4(), None)
    return render(request, "quality/ministry_followup_form.html", context)


@login_required
@capability_required(MANAGE)
def ministry_followup_edit(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    """GET لمتابعةٍ قائمة؛ وPOST ينشئها بهذا المعرّف أو يحدّثها."""
    school = request.school  # type: ignore[attr-defined]
    if request.method != "POST":
        followup = selectors.managed_followup(school, request.user, pk)  # type: ignore[arg-type]
        context = _form_context(request, pk, followup)
        return render(request, "quality/ministry_followup_form.html", context)
    data = services.parse_post(request.POST)
    try:
        services.save_followup(school, pk, data, request.FILES.getlist("attachments"), request)
    except (services.MinistryError, ValidationError) as exc:
        text = " ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc)
        messages.error(request, text)
        context = _form_context(request, pk, selectors.find_followup(school, pk), data)
        return render(request, "quality/ministry_followup_form.html", context)
    messages.success(request, "حُفظت المتابعة.")
    return redirect(f"{reverse('ministry_followup_detail', args=[pk])}?saved=1")


@login_required
@capability_required(MANAGE)
@require_GET
def ministry_followup_detail(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    user: Any = request.user
    followup = selectors.managed_followup(school, user, pk)
    keys = f"ministry-followup:{user.pk}:{pk} ministry-followup:{user.pk}:new"
    context = {
        "followup": followup,
        "recommendations": selectors.recommendations_of(followup),
        "attachments": selectors.attachments_of(followup),
        "statuses": RECOMMENDATION_STATUS,
        "draft_clear": keys if request.GET.get("saved") else "",
    }
    return render(request, "quality/ministry_followup_detail.html", context)


@login_required
@capability_required(MANAGE)
@require_POST
def ministry_followup_delete(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    followup = selectors.managed_followup(school, request.user, pk)  # type: ignore[arg-type]
    services.delete_followup(followup, request)
    messages.success(request, "حُذفت المتابعة.")
    return redirect("ministry_followups_board")


@login_required
@capability_required(MANAGE)
@require_GET
def ministry_followup_download(
    request: HttpRequest, pk: uuid.UUID, file_pk: uuid.UUID
) -> FileResponse:
    """التنزيلُ عبر هذا العرض وحدَه بعد فحص الصلاحية — لا رابطَ وسائطٍ مباشر."""
    school = request.school  # type: ignore[attr-defined]
    followup = selectors.managed_followup(school, request.user, pk)  # type: ignore[arg-type]
    row = selectors.attachment_for_download(followup, file_pk)
    name = f"{followup.entity_code}-{followup.follow_date}"
    suffix = PurePath(row.file.name or "").suffix
    services.log_download(row, followup, request)
    return FileResponse(row.file.open("rb"), as_attachment=True, filename=name + suffix)


@login_required
@require_GET
def ministry_recommendations_mine(request: HttpRequest) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    context = {
        "rows": selectors.mine(school, request.user),  # type: ignore[arg-type]
        "statuses": RECOMMENDATION_STATUS,
    }
    return render(request, "quality/ministry_recommendations_mine.html", context)


@login_required
@require_POST
def ministry_recommendation_update(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    rec, manage = selectors.recommendation_for_user(school, request.user, pk)  # type: ignore[arg-type]
    try:
        services.update_recommendation(
            rec,
            request.POST.get("status", ""),
            request.POST.get("note", ""),
            request.FILES.get("evidence"),
            request,
        )
        messages.success(request, "حُدّثت التوصية.")
    except services.MinistryError as exc:
        messages.error(request, str(exc))
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    # العودةُ بقيمةٍ معلومةٍ لا برابطٍ من المستخدم.
    if manage and request.POST.get("back") == "detail":
        return redirect("ministry_followup_detail", rec.followup_id)
    return redirect("ministry_recommendations_mine")


@login_required
@require_GET
def ministry_recommendation_evidence(request: HttpRequest, pk: uuid.UUID) -> FileResponse:
    school = request.school  # type: ignore[attr-defined]
    rec, _manage = selectors.recommendation_for_user(school, request.user, pk)  # type: ignore[arg-type]
    if not rec.evidence:
        raise Http404
    suffix = PurePath(rec.evidence.name or "").suffix
    services.log_download(rec, rec.followup, request)
    name = f"evidence-{str(rec.pk)[:8]}{suffix}"
    return FileResponse(rec.evidence.open("rb"), as_attachment=True, filename=name)
