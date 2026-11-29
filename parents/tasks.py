"""مهامُّ «التقرير الشهري» الخلفيّة (W-20261129-004)."""

from __future__ import annotations

from celery import shared_task

from core.celery_tasks import TenantRLSTask


@shared_task(
    base=TenantRLSTask,
    name="parents.generate_monthly_reports",
    soft_time_limit=1700,
    time_limit=1800,
)
def generate_monthly_reports(cycle_id: str, school_id: str) -> int:
    """يولّد تقاريرَ الدورة المعتمدة؛ الدورةُ التي أُسقط اعتمادُها لا يُولَّد لها شيء."""
    from .models import MonthlyReportCycle
    from .monthly_services import generate_reports

    cycle = (
        MonthlyReportCycle.objects.select_related("school", "batch")
        .filter(pk=cycle_id, school_id=school_id, approved_at__isnull=False)
        .first()
    )
    return generate_reports(cycle) if cycle else 0
