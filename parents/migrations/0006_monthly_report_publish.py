"""اعتمادُ التقرير الشهري وتوليدُه، وشهرُ دفعة الروابط (W-20261129-004)."""

from datetime import date

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("parents", "0005_rls_monthly_report"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # الدفعاتُ المرفوعة قبل الحقل تُملأ «نوفمبر 2026» عند إضافة العمود، ولا يبقى
        # التاريخُ افتراضاً بعدها (قيمةُ بياناتٍ موضعُها الهجرة لا المنطق).
        migrations.AddField(
            model_name="parentreportbatch",
            name="report_month",
            field=models.DateField(
                blank=True, default=date(2026, 11, 1), null=True, verbose_name="شهر التقرير"
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="monthlyreportcycle",
            name="approved_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="اعتُمدت في"),
        ),
        migrations.AddField(
            model_name="monthlyreportcycle",
            name="approved_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
                verbose_name="اعتمدها",
            ),
        ),
        migrations.AddField(
            model_name="monthlyreportcycle",
            name="batch",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="monthly_cycles",
                to="parents.parentreportbatch",
                verbose_name="دفعة الروابط",
            ),
        ),
        migrations.AddField(
            model_name="monthlyreportcycle",
            name="generated_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="اكتمل التوليد في"),
        ),
        migrations.AddField(
            model_name="monthlyreportcycle",
            name="failed_count",
            field=models.PositiveIntegerField(default=0, verbose_name="تقارير تعذّر توليدها"),
        ),
    ]
