"""تعيينُ مشرف كلّ جناحٍ لا تعيينَ له — قبل التوقّف عن قراءة `Wing.supervisor` (W-20261201-006).

`0087` نسخت الأجنحةَ النشطةَ في أحدث عامٍ وحدَه، فبقيت غيرُ النشطة والأعوامُ السابقةُ بلا تعيين.
هجرةُ بياناتٍ فقط (توسيعٌ): العمودُ وقيدُه باقيان، وإعادتُها لا تكرّر، وعكسُها لا شيء.
"""

import datetime
import logging

from django.db import migrations
from django.db.models import Q

logger = logging.getLogger(__name__)

ROLE = "wing_supervisor"


def _year_start(year: str) -> datetime.date:
    """أوّلُ سبتمبر من سنة العام الدراسيّ — كما في `0087`."""
    try:
        return datetime.date(int(year[:4]), 9, 1)
    except (TypeError, ValueError):
        return datetime.date.today()


def assign_remaining_supervisors(apps, schema_editor):
    """لكلّ جناحٍ فيه مشرفٌ بلا تعيينِ مشرف: تعيينٌ من بداية عامه.

    الأعوامُ السابقةُ تنتهي بنهاية عامها (31 أغسطس) فلا يتصادم الشخصُ مع قيد «الدورِ نفسِه في
    جناحين»، وأحدثُ عامٍ مفتوح. والنشطةُ أوّلاً: فإن تصادم جناحان على شخصٍ واحدٍ فاز النشط،
    ويُترك الآخرُ بلا تعيين (القاعدةُ ترفضه) ويُسجَّل معرّفُه.
    """
    Wing = apps.get_model("core", "Wing")
    WingAssignment = apps.get_model("core", "WingAssignment")
    latest: dict = {}
    for school_id, year in Wing.objects.values_list("school_id", "academic_year"):
        if year > latest.get(school_id, ""):
            latest[school_id] = year

    pending = Wing.objects.filter(supervisor__isnull=False).order_by(
        "-is_active", "-academic_year", "order", "code"
    )
    for wing in pending:
        if WingAssignment.objects.filter(wing=wing, role=ROLE).exists():
            continue
        start = _year_start(wing.academic_year)
        end = None
        if wing.academic_year != latest.get(wing.school_id):
            end = start.replace(year=start.year + 1) - datetime.timedelta(days=1)
        clash = WingAssignment.objects.filter(
            Q(role=ROLE) | Q(wing=wing),
            Q(end_date__isnull=True) | Q(end_date__gte=start),
            user_id=wing.supervisor_id,
        )
        if end is not None:
            clash = clash.filter(start_date__lte=end)
        if clash.exists():
            logger.warning("wing %s: supervisor not copied (overlapping assignment)", wing.pk)
            continue
        WingAssignment.objects.get_or_create(
            wing=wing,
            role=ROLE,
            user_id=wing.supervisor_id,
            defaults={"start_date": start, "end_date": end},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0089_capability_grant_monthly_report"),
    ]

    operations = [
        migrations.RunPython(assign_remaining_supervisors, migrations.RunPython.noop),
    ]
