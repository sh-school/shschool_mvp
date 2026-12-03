"""تقليص Wing.supervisor (2 من 2): حذف العمود `core_wing.supervisor_id` من القاعدة.

الخطوة 1 (#1589، حارسة 0093) أزالت الحقل من الكود والحالة وأسقطت قيد المفتاح الأجنبي؛ والعمود باقٍ بلا كاتب ولا قارئ.
هنا يُعاد الحقل إلى الحالة وحدها (العمود قائم بقيد `db_constraint=False`) ثم يُحذف RemoveField العمودَ والحالة معًا،
فالحالة النهائية لا تتغيّر. والعكس يعيد العمود nullable فارغًا (المشرفون محفوظون في WingAssignment).
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0093_wing_drop_supervisor_state")]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AddField(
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
            database_operations=[],
        ),
        migrations.RemoveField(model_name="wing", name="supervisor"),
    ]
