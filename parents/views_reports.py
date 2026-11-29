"""شاشاتُ «تقارير أولياء الأمور» للمطوّر وحدَه، والرابطُ العامّ `/r/<رمز>/` (W-20261129-001)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from core.audit_export import log_export
from core.developer_access import developer_only
from core.export_utils import excel_to_response, generate_export_filename
from core.models import School
from core.ratelimit_safe import ratelimit

from . import report_selectors, report_services
from .report_export import build_links_workbook


def _school(request: HttpRequest) -> School:
    school: School | None = getattr(request, "school", None)
    if school is None:
        raise PermissionDenied
    return school


@developer_only
@require_http_methods(["GET", "POST"])
def report_batches(request: HttpRequest) -> HttpResponse:
    school = _school(request)
    summary = None
    if request.method == "POST":
        upload = request.FILES.get("archive")
        try:
            if upload is None:
                raise report_services.UploadError("اختر ملف ZIP.")
            summary = report_services.upload_batch(
                school, request.POST.get("title", ""), upload, request.user
            )
        except report_services.UploadError as exc:
            messages.error(request, str(exc))
    return render(
        request,
        "parents/reports/batches.html",
        {"batches": report_selectors.batches_with_counts(school), "summary": summary},
    )


@developer_only
def report_batch_detail(request: HttpRequest, batch_id: UUID) -> HttpResponse:
    batch = report_selectors.batch_or_404(_school(request), batch_id)
    return render(
        request,
        "parents/reports/batch_detail.html",
        {
            "batch": batch,
            "links": report_selectors.batch_links(batch),
            "max_attempts": report_services.MAX_ATTEMPTS,
        },
    )


@developer_only
@require_POST
def report_batch_revoke(request: HttpRequest, batch_id: UUID) -> HttpResponse:
    batch = report_selectors.batch_or_404(_school(request), batch_id)
    report_services.revoke_batch(batch)
    messages.success(request, "أُلغيت الدفعةُ وكلُّ روابطها.")
    return redirect("parent_report_batch", batch_id=batch.pk)


@developer_only
@require_POST
def report_link_revoke(request: HttpRequest, link_id: UUID) -> HttpResponse:
    link = report_selectors.link_or_404(_school(request), link_id)
    report_services.revoke_link(link)
    messages.success(request, "أُلغي الرابط.")
    return redirect("parent_report_batch", batch_id=link.batch_id)


@developer_only
@require_POST
def report_batch_xlsx(request: HttpRequest, batch_id: UUID) -> HttpResponse:
    school = _school(request)
    batch = report_selectors.batch_or_404(school, batch_id)

    def url_for(token: str) -> str:
        return request.build_absolute_uri(reverse("parent_report_open", args=[token]))

    workbook, rows = build_links_workbook(batch, url_for)
    log_export(request, "parents.report_links_xlsx", rows=rows, object_id=str(batch.pk))
    response: HttpResponse = excel_to_response(
        workbook, generate_export_filename("parents", "report_links", "xlsx"), school
    )
    response["Cache-Control"] = "no-store, private"
    return response


def _private(response: HttpResponse) -> HttpResponse:
    """لا تخزينَ ولا فهرسةَ ولا تسريبَ للرابط في Referer إلى خارج المنصّة."""
    response["Cache-Control"] = "no-store, private, max-age=0"
    response["Pragma"] = "no-cache"
    response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    response["Referrer-Policy"] = "same-origin"
    return response


def _page(request: HttpRequest, status: int = 200, **context: Any) -> HttpResponse:
    return _private(render(request, "parents/reports/open.html", context, status=status))


@require_http_methods(["GET", "POST"])
@ratelimit(key="ip", rate="30/m", method=["GET", "POST"], block=True)
def report_open(request: HttpRequest, token: str) -> HttpResponse:
    """الرمزُ الخاطئُ والملغى والمنتهي جوابٌ واحدٌ لا يميّز بينها ولا يعرض شيئاً."""
    link = report_services.find_open_link(token)
    if link is None:
        return _page(request, status=404, state="gone")
    if report_services.is_locked(link):
        return _page(request, status=403, state="locked")
    if request.method != "POST":
        return _page(request, state="form")
    if not report_services.verify_and_open(link, request.POST.get("digits", "")):
        if report_services.is_locked(link):
            return _page(request, status=403, state="locked")
        return _page(request, state="form", wrong=True)
    # يمرّ عبر الخادم: لا رابطَ تخزينٍ مباشرٌ يخرج إلى المتصفّح. والملفُّ محدودُ الحجم عند الرفع.
    with link.file.open("rb") as handle:
        return _private(HttpResponse(handle.read(), content_type="application/pdf"))
