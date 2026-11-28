"""شاشاتُ متابعة الأداء الإداريّ والأكاديميّ — القراءةُ في selectors والكتابةُ في services.

المديرُ ونائبُ القسم يُنشئان ويعدّلان، والحصرُ بحسب الاستمارة في كلّ شاشة؛ والموظّفُ المُتابَعُ يقرأ
متابعاته وحدَها؛ وغيرُهم 403.
"""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from typing import Any

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse, QueryDict
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from core.audit_export import log_export
from core.audit_repr import masked_repr
from core.capabilities import capability_required
from core.exports import messages as export_messages
from core.exports.services import error_response, respond_export
from core.models import CustomUser
from core.pdf_utils import content_disposition

from . import supervisor_followup_exports as exports
from . import supervisor_followup_selectors as selectors
from . import supervisor_followup_services as services
from .supervisor_followup_indicators import DEFAULT_CODE, RATINGS, FollowUpForm
from .supervisor_followup_models import SupervisorFollowUp

logger = logging.getLogger(__name__)

VIEW = "quality.supervisor_followup_view"
# بوّابةُ الإدارة لأيّ قسم، ثمّ `selectors.require_manage` تقصرها على استمارات قسمه.
MANAGE = "quality.followup_manage"


def locked_response(request: HttpRequest) -> HttpResponse:
    """403 برسالةٍ واضحة لتعديل متابعةٍ أقرّها المشرف أو حذفِها."""
    return render(request, "quality/supervisor_followup_locked.html", status=403)


def _new_key(request: HttpRequest, code: str, supervisor_id: Any) -> str:
    """مفتاحُ المسودة المحلّيّة لمتابعةٍ جديدة — لكلّ استمارةٍ مفتاحُها (ومفتاحُ 19 كما كان)."""
    scope = "new" if code == DEFAULT_CODE else f"new-{code}"
    return f"supervisor-followup:{request.user.pk}:{scope}:{supervisor_id}"


def _form_context(
    request: HttpRequest,
    pk: uuid.UUID,
    supervisor: CustomUser,
    followup: SupervisorFollowUp | None,
    data: services.FormData | None = None,
    code: str = "",
) -> dict[str, Any]:
    """`data` ما أُرسل ورُفض (فلا يضيع)، وإلا فمن المتابعة المحفوظة."""
    school = request.school  # type: ignore[attr-defined]
    day = followup.follow_date if followup else timezone.localdate()
    if data is not None:
        try:
            day = dt.date.fromisoformat(data.follow_date)
        except ValueError:
            data.follow_date = day.isoformat()
    form: FollowUpForm = followup.form if followup else selectors.get_form(code)
    previous = selectors.previous_saved(school, supervisor, day, followup, form.code)
    items = selectors.review_items(school, followup, previous)
    detail = selectors.detail_context(school, followup) if followup else None
    if data is None:
        data = services.stored_data(day, followup, detail, items)
    # مفتاحُ المسودة المحلّيّة: معرّفاتٌ بلا أسماء؛ و`version` يُسقط مسودةً أقدمَ من المحفوظ.
    new_key = _new_key(request, form.code, supervisor.pk)
    edit_key = f"supervisor-followup:{request.user.pk}:{pk}"
    stamp = followup or previous
    summary = selectors.attendance_summary(school, supervisor, day, previous)
    # الاستمارةُ لحامل MANAGE وحدَه، فالقرائنُ لا تصل المشرف.
    evidence = (
        selectors.indicator_evidence(school, supervisor, summary.period_start, summary.period_end)
        if form.has_evidence
        else {}
    )
    cells = selectors.group_cells(form)
    return {
        "pk": pk,
        "department": selectors.department_name(school, supervisor, form),
        "form": form,
        "followup": followup,
        "supervisor": supervisor,
        "data": data,
        "day": day,
        "summary": summary,
        "reviews": [(r, *data.reviews.get(str(r.pk), ("pending", ""))) for r in items],
        "rows": [
            (n, text, *data.scores.get(n, ("", "")), evidence.get(n, ""), cells.get(n))
            for n, text in form.indicators
        ],
        "ratings": RATINGS,
        "today": timezone.localdate(),
        "draft_key": edit_key if followup else new_key,
        "draft_version": stamp.updated_at.isoformat() if stamp else "none",
        "draft_clear": f"{edit_key} {new_key}" if request.GET.get("saved") else "",
    }


@login_required
@capability_required(VIEW)
def supervisor_followup_list(request: HttpRequest) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    user: Any = request.user
    context = selectors.list_context(school, user=user, code=request.GET.get("form", ""))
    return render(request, "quality/supervisor_followup_list.html", context)


@login_required
@capability_required(MANAGE)
def supervisor_followup_new(request: HttpRequest, supervisor_id: uuid.UUID) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    form = selectors.get_form(request.GET.get("form", ""))
    selectors.require_manage(request.user, form)
    code = form.code
    supervisor = selectors.supervisors(school, code).filter(pk=supervisor_id).first()
    if supervisor is None:
        raise Http404
    draft = selectors.open_draft(school, supervisor, code)
    if draft is not None:
        return redirect("supervisor_followup_edit", pk=draft.pk)
    context = _form_context(request, uuid.uuid4(), supervisor, None, code=code)
    return render(request, "quality/supervisor_followup_form.html", context)


@login_required
@capability_required(MANAGE)
def supervisor_followup_edit(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    """GET لمتابعةٍ قائمة؛ وPOST ينشئها بهذا المعرّف أو يحدّثها."""
    school = request.school  # type: ignore[attr-defined]
    if request.method != "POST":
        followup = selectors.get_follow_up(school, pk)
        selectors.require_manage(request.user, followup.form)
        if followup.is_locked:
            return locked_response(request)
        context = _form_context(request, pk, followup.supervisor, followup)
        return render(request, "quality/supervisor_followup_form.html", context)
    data = services.parse_post(request.POST)
    final = request.POST.get("action") == "save"
    code = request.POST.get("form_code", "")
    target = selectors.target_form(school, pk, code)
    selectors.require_manage(request.user, target)
    try:
        followup = services.save_follow_up(
            school,
            pk,
            supervisor_id=request.POST.get("supervisor", ""),
            data=data,
            final=final,
            request=request,
            form_code=code,
        )
    except services.FollowUpLocked:
        return locked_response(request)
    except services.FollowUpError as error:
        messages.error(request, str(error))
        existing = selectors.follow_ups(school).filter(pk=pk).first()
        supervisor = (
            existing.supervisor
            if existing
            else selectors.get_supervisor(school, request.POST.get("supervisor", ""), code)
        )
        context = _form_context(request, pk, supervisor, existing, data, code)
        return render(request, "quality/supervisor_followup_form.html", context)
    done = followup.status != "draft"
    messages.success(request, "حُفظت المتابعة." if done else "حُفظت المسودة.")
    name = "supervisor_followup_detail" if done else "supervisor_followup_edit"
    return redirect(f"{reverse(name, args=[followup.pk])}?saved=1")


@login_required
@capability_required(VIEW)
def supervisor_followup_detail(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    school = request.school  # type: ignore[attr-defined]
    followup = selectors.readable_follow_up(school, request.user, pk)
    manage = selectors.can_manage_form(request.user, followup.form)
    context = selectors.detail_context(school, followup)
    scores = context.pop("scores")
    cells = selectors.group_cells(followup.form)
    evidence = (
        selectors.indicator_evidence(
            school, followup.supervisor, followup.period_start, followup.period_end
        )
        if manage and followup.form.has_evidence
        else {}
    )
    context.update(
        followup=followup,
        form=followup.form,
        can_manage=manage,
        can_acknowledge=followup.status == "sent" and followup.supervisor_id == request.user.pk,
        rows=[
            (n, t, scores.get(n), evidence.get(n, ""), cells.get(n))
            for n, t in followup.form.indicators
        ],
        department=selectors.department_name(school, followup.supervisor, followup.form),
        draft_clear=(
            f"supervisor-followup:{request.user.pk}:{pk} "
            f"{_new_key(request, followup.form_code, followup.supervisor_id)}"
            if request.GET.get("saved")
            else ""
        ),
    )
    return render(request, "quality/supervisor_followup_detail.html", context)


@login_required
@capability_required(VIEW)
@xframe_options_sameorigin
def supervisor_followup_pdf(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    """نموذج 19 PDF: معاينةٌ inline (إطارٌ من الأصل نفسِه لهذه الاستجابة وحدَها)، و`?download=1` عبر مركز التصدير."""
    school = request.school  # type: ignore[attr-defined]
    followup = selectors.readable_follow_up(school, request.user, pk)
    params = QueryDict(mutable=True)
    params["pk"] = str(followup.pk)
    if request.GET.get("download"):
        return respond_export(request, exports.KIND, params=params)
    who = masked_repr(followup.supervisor)
    log_export(
        request,
        "quality.supervisor_followup_pdf",
        rows=1,
        object_id=followup.pk,
        object_repr=f"متابعة أداء — نموذج {followup.form_code} — {who} — {followup.follow_date}",
    )
    try:
        result = exports.build_followup_pdf(school, request.user, params)
    except Exception:  # noqa: BLE001 — تعذُّرُ التوليد رسالةٌ ثابتةٌ لا 500 ولا نصَّ استثناء
        logger.error("supervisor_followup_pdf_failed id=%s", followup.pk)
        return error_response(request, 503, export_messages.FAILED)
    response = HttpResponse(result.content, content_type=result.content_type)
    response["Content-Disposition"] = content_disposition(result.filename, as_attachment=False)
    return response


@login_required
@capability_required(VIEW)
def supervisor_followup_pdf_view(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    """صفحةٌ عارضةٌ حول الملفّ: رجوعٌ وتنزيلٌ وطباعة."""
    school = request.school  # type: ignore[attr-defined]
    followup = selectors.readable_follow_up(school, request.user, pk)
    context = {
        "followup": followup,
        "form": followup.form,
        "can_manage": selectors.can_manage_form(request.user, followup.form),
    }
    return render(request, "quality/supervisor_followup_pdf_view.html", context)


@login_required
@capability_required(MANAGE)
@require_POST
def supervisor_followup_delete(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    followup = selectors.get_follow_up(request.school, pk)  # type: ignore[attr-defined]
    selectors.require_manage(request.user, followup.form)
    try:
        services.delete_follow_up(followup, request)
    except services.FollowUpLocked:
        return locked_response(request)
    messages.success(request, "حُذفت المتابعة.")
    return redirect("supervisor_followup_list")
