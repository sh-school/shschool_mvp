import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0089_capability_grant_monthly_report"),
        ("operations", "0001_initial"),
        ("parents", "0003_remove_parentreportlink_failed_attempts"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="MonthlyReportCycle",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("month", models.DateField(verbose_name="الشهر")),
                ("period_line", models.CharField(max_length=160, verbose_name="سطر الفترة")),
                ("closes_at", models.DateTimeField(verbose_name="موعد الإغلاق")),
                (
                    "closed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="أُغلقت في"),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإنشاء"),
                ),
                (
                    "opened_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="فتحها",
                    ),
                ),
                (
                    "school",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="monthly_report_cycles",
                        to="core.school",
                        verbose_name="المدرسة",
                    ),
                ),
            ],
            options={
                "verbose_name": "دورة التقرير الشهري",
                "verbose_name_plural": "دورات التقرير الشهري",
                "ordering": ["-month"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("school", "month"), name="unique_monthly_report_cycle_month"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="MonthlyReportEntry",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                (
                    "academic",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("excellent", "ممتاز"),
                            ("very_good", "جيد جدا"),
                            ("good", "جيد"),
                            ("fair", "مقبول"),
                            ("weak", "ضعيف"),
                        ],
                        default="",
                        max_length=12,
                        verbose_name="المستوى الأكاديمي",
                    ),
                ),
                (
                    "behavior",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("committed_active", "ملتزم ومشارك"),
                            ("committed_passive", "ملتزم وغير مشارك"),
                            ("uncommitted_sometimes", "غير ملتزم ويشارك أحيانا"),
                            ("uncommitted_passive", "غير ملتزم وغير مشارك"),
                        ],
                        default="",
                        max_length=24,
                        verbose_name="المستوى السلوكي",
                    ),
                ),
                (
                    "notes",
                    models.JSONField(blank=True, default=list, verbose_name="الملاحظات"),
                ),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="آخر تعديل")),
                (
                    "class_group",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="+",
                        to="core.classgroup",
                        verbose_name="الشعبة",
                    ),
                ),
                (
                    "cycle",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="entries",
                        to="parents.monthlyreportcycle",
                        verbose_name="الدورة",
                    ),
                ),
                (
                    "school",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="monthly_report_entries",
                        to="core.school",
                        verbose_name="المدرسة",
                    ),
                ),
                (
                    "student",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="monthly_report_entries",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="الطالب",
                    ),
                ),
                (
                    "subject",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="+",
                        to="operations.subject",
                        verbose_name="المادة",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="آخر من عدّل",
                    ),
                ),
            ],
            options={
                "verbose_name": "سطر التقرير الشهري",
                "verbose_name_plural": "سطور التقرير الشهري",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("cycle", "student", "class_group", "subject"),
                        name="unique_monthly_report_entry",
                    )
                ],
            },
        ),
    ]
