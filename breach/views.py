"""
breach/views.py — SchoolOS v5
إدارة خرق البيانات (PDPPL م.11 + NCSA 72h)
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.utils import timezone

from core.capabilities import capability_required
from core.models import BreachReport

from . import selectors
from .forms import (
    BreachEditForm,
    BreachReportForm,
    ClosedAddendumForm,
    IndividualsAssessmentForm,
    IndividualsNotifiedForm,
    NcsaNoticeForm,
)
from .services import (
    InvalidTransitionError,
    add_closed_addendum,
    assess_individuals,
    complete_ncsa_notice,
    record_individuals_notified,
    record_ncsa_notice,
    register_breach,
    transition,
    update_breach,
)


@login_required
@capability_required("breach.manage")
def dashboard(request):
    reports = selectors.school_reports(request.school)
    stats = selectors.dashboard_stats(reports)
    return render(
        request,
        "breach/dashboard.html",
        {
            "reports": reports,
            "stats": stats,
            # اللونُ يحمل التنبيه: مهلةٌ فائتةٌ حمراء، وخرقٌ نشطٌ كهرمانيّ، وصفرُهما أخضر.
            "overdue_tone": "red" if stats["overdue"] else "green",
            "active_tone": "amber" if stats["active"] else "green",
            "individuals_tone": (
                "red"
                if stats["individuals_overdue"]
                else "amber"
                if stats["individuals_pending"]
                else "green"
            ),
            "individuals_sub": (
                f"منها {stats['individuals_overdue']} فات موعدُه"
                if stats["individuals_overdue"]
                else ""
            ),
        },
    )


@login_required
@capability_required("breach.manage")
def create(request):
    school = request.school

    if request.method == "POST":
        form = BreachReportForm(request.POST, school=school)
        if form.is_valid():
            breach = register_breach(form=form, user=request.user, school=school, request=request)
            return redirect("breach:detail", pk=breach.pk)
    else:
        form = BreachReportForm(
            school=school,
            initial={
                "discovered_at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
                "affected_count": 0,
            },
        )
    return render(request, "breach/form.html", {"form": form})


@login_required
@capability_required("breach.manage")
def edit(request, pk):
    school = request.school
    breach = selectors.breach_for_school(pk, school)
    if breach.status == "resolved":
        messages.error(request, "لا يُعدَّل خرقٌ مُغلق.")
        return redirect("breach:detail", pk=pk)

    if request.method == "POST":
        form = BreachEditForm(request.POST, instance=breach, school=school)
        if form.is_valid():
            try:
                update_breach(breach, form, user=request.user, request=request)
            except InvalidTransitionError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(request, "حُفظ التعديل.")
            return redirect("breach:detail", pk=pk)
    else:
        form = BreachEditForm(instance=breach, school=school)
    return render(request, "breach/form.html", {"form": form, "breach": breach, "is_edit": True})


@login_required
@capability_required("breach.manage")
def detail(request, pk):
    breach = selectors.breach_for_school(pk, request.school)
    hours = breach.hours_remaining
    return render(
        request,
        "breach/detail.html",
        {
            "breach": breach,
            "channels": BreachReport.INDIVIDUALS_CHANNELS,
            "history": selectors.history_for(breach),
            "addenda": selectors.addenda_for(breach),
            # اللونُ يحمل التنبيه كما في اللوحة: 12 ساعةً فأقلّ كهرمانيّ.
            "remaining_tone": "amber" if hours is not None and hours <= 12 else "green",
            "severity_tone": {"critical": "red", "high": "red", "medium": "amber"}.get(
                breach.severity, "green"
            ),
            "status_tone": {"discovered": "red", "assessing": "amber", "notified": "green"}.get(
                breach.status, "teal"
            ),
            # الساعاتُ تُقتطع فيظهر «0» قبل الفوات بدقائق — يُقال ذلك صراحةً.
            "remaining_sub": "أقلّ من ساعة" if hours == 0 else "حتى موعد إشعار NCSA",
            "overdue_sub": (
                f"كان الموعد {timezone.localtime(breach.ncsa_deadline):%d/%m %H:%M}"
                if breach.is_overdue
                else ""
            ),
        },
    )


@login_required
@capability_required("breach.manage")
def update_status(request, pk):
    if request.method != "POST":
        return redirect("breach:detail", pk=pk)

    breach = selectors.breach_for_school(pk, request.school)
    try:
        transition(breach, request.POST.get("status", ""), user=request.user, request=request)
    except InvalidTransitionError as exc:
        messages.error(request, str(exc))

    return redirect("breach:detail", pk=pk)


def _first_error(form) -> str:
    """أوّلُ خطأٍ في النموذج نصّاً عربيّاً للرسالة — الإجراءاتُ هنا أزرارٌ في صفحة التفاصيل لا صفحاتٌ."""
    for errors in form.errors.values():
        return errors[0]
    return "بياناتٌ غيرُ صالحة."


def _post_action(request, pk, form_cls, apply, ok_message, **form_kwargs):
    """قالبُ إجراءاتِ POST على الخرق: يتحقّق ثمّ ينفّذ الخدمةَ ويعيد إلى التفاصيل برسالة."""
    if request.method != "POST":
        return redirect("breach:detail", pk=pk)
    breach = selectors.breach_for_school(pk, request.school)
    form = form_cls(request.POST, **{k: v(breach) for k, v in form_kwargs.items()})
    if not form.is_valid():
        messages.error(request, _first_error(form))
        return redirect("breach:detail", pk=pk)
    try:
        apply(breach, form.cleaned_data)
    except InvalidTransitionError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, ok_message)
    return redirect("breach:detail", pk=pk)


@login_required
@capability_required("breach.manage")
def ncsa_notice(request, pk):
    """تسجيلُ إشعار NCSA الأوّل (مكتملاً أو مبدئيّاً بأسباب النقص وموعد الاستكمال)."""
    return _post_action(
        request,
        pk,
        NcsaNoticeForm,
        lambda breach, d: record_ncsa_notice(
            breach,
            complete=not d["is_initial"],
            missing_reasons=d["missing_reasons"],
            completion_due_at=d["completion_due_at"],
            user=request.user,
            request=request,
        ),
        "سُجّل إشعارُ NCSA.",
    )


@login_required
@capability_required("breach.manage")
def ncsa_complete(request, pk):
    if request.method != "POST":
        return redirect("breach:detail", pk=pk)
    breach = selectors.breach_for_school(pk, request.school)
    try:
        complete_ncsa_notice(breach, user=request.user, request=request)
    except InvalidTransitionError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "سُجّل استكمالُ إشعار NCSA.")
    return redirect("breach:detail", pk=pk)


@login_required
@capability_required("breach.manage")
def individuals_assess(request, pk):
    """تقديرُ لزوم إخطار الأفراد المتأثّرين وموعدِه، أو سببِ عدم اللزوم."""
    return _post_action(
        request,
        pk,
        IndividualsAssessmentForm,
        lambda breach, d: assess_individuals(
            breach,
            required=d["required"],
            note=d["note"],
            deadline=d["deadline"],
            user=request.user,
            request=request,
        ),
        "سُجّل تقديرُ إخطار الأفراد.",
        breach=lambda breach: breach,
    )


@login_required
@capability_required("breach.manage")
def individuals_notified(request, pk):
    return _post_action(
        request,
        pk,
        IndividualsNotifiedForm,
        lambda breach, d: record_individuals_notified(
            breach, channel=d["channel"], user=request.user, request=request
        ),
        "سُجّل إخطارُ الأفراد المتأثّرين.",
    )


@login_required
@capability_required("breach.manage")
def closed_addendum(request, pk):
    """إضافةُ ملحق تقييمٍ بعد الإغلاق (POST فقط؛ الملحقُ لا يُعدَّل ولا يُحذف)."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    return _post_action(
        request,
        pk,
        ClosedAddendumForm,
        lambda breach, d: add_closed_addendum(
            breach,
            ncsa_notified=d["ncsa_notified"],
            ncsa_reason=d["ncsa_reason"],
            individuals_required=d["individuals_required"],
            individuals_reason=d["individuals_reason"],
            affected_count=d["affected_count"],
            containment_update=d["containment_update"],
            user=request.user,
            request=request,
        ),
        "أُضيف ملحقُ التقييم.",
    )


@login_required
@capability_required("breach.manage")
def breach_pdf(request, pk):
    breach = selectors.breach_for_school(pk, request.school)
    from django.template.loader import render_to_string

    from core.audit_export import log_export
    from core.pdf_utils import render_pdf

    log_export(
        request,
        "breach.report_pdf",
        rows=1,
        object_id=breach.pk,
        object_repr=f"تقرير خرق — {breach.title}",
    )
    html = render_to_string(
        "breach/pdf_report.html",
        {
            "breach": breach,
            "addenda": selectors.addenda_for(breach),
            "generated_at": timezone.now(),
            "generated_by": request.user,
        },
    )
    return render_pdf(html, f"breach_{breach.pk}.pdf")
