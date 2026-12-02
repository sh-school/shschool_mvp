"""تقليص Wing.supervisor (1 من 2): يخرج الحقل من الكود والحالة ويبقى العمود بقيمه بلا قيد.

قاعدة الهجرات تجعل الحذف على إصدارين: النسخة القديمة تخدم أثناء النشر وتختار أعمدة Wing بأسمائها.
حذف العمود طلب لاحق بأمر المالك، فلا DROP COLUMN هنا.
"""

import importlib
import logging

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

logger = logging.getLogger(__name__)


def guard_remaining_supervisors(apps, schema_editor):
    """يلتقط أي قيمة كُتبت في نافذة النشر ثم يعدّ ما بقي بلا تعيين (تحذير بالعدد وحده)."""
    copier = importlib.import_module("core.migrations.0090_wing_supervisor_to_assignments")
    copier.assign_remaining_supervisors(apps, schema_editor)

    Wing = apps.get_model("core", "Wing")
    WingAssignment = apps.get_model("core", "WingAssignment")
    assigned = WingAssignment.objects.filter(role="wing_supervisor").values("wing_id")
    left = Wing.objects.filter(supervisor__isnull=False).exclude(pk__in=assigned).count()
    if left:
        # أجنحةٌ تصادم مشرفها مع تعيين آخر فتركتها 0090 عمدًا؛ والمنصة لا تقرؤها منذ #1580.
        logger.warning("wings left without supervisor assignment: %d", left)


class Migration(migrations.Migration):
    dependencies = [("core", "0092_profile_drop_birth_date_column")]

    operations = [
        migrations.RunPython(guard_remaining_supervisors, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="wing", name="unique_wing_supervisor_per_year"),
        migrations.SeparateDatabaseAndState(
            state_operations=[migrations.RemoveField(model_name="wing", name="supervisor")],
            # يسقط قيد المفتاح الأجنبي وحده ويبقى العمود، كي لا يفشل حذف مستخدم معرّفه في العمود.
            database_operations=[
                migrations.AlterField(
                    model_name="wing",
                    name="supervisor",
                    field=models.ForeignKey(
                        blank=True,
                        null=True,
                        db_constraint=False,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="supervised_wings",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="المشرف الإداريّ",
                    ),
                )
            ],
        ),
    ]
