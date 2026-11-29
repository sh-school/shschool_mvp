"""جدولا «تقارير أولياء الأمور»: الدفعةُ ورابطُ كلّ طالب (W-20261129-001)."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import parents.models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("core", "0088_erasure_dual_signature"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ParentReportBatch",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("title", models.CharField(max_length=120, verbose_name="عنوان الدفعة")),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإنشاء"),
                ),
                (
                    "revoked_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="تاريخ الإلغاء"),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="رفعها",
                    ),
                ),
                (
                    "school",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="parent_report_batches",
                        to="core.school",
                        verbose_name="المدرسة",
                    ),
                ),
            ],
            options={
                "verbose_name": "دفعة تقارير أولياء الأمور",
                "verbose_name_plural": "دفعات تقارير أولياء الأمور",
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="ParentReportLink",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                (
                    "token",
                    models.CharField(max_length=64, unique=True, verbose_name="رمز الرابط"),
                ),
                (
                    "file",
                    models.FileField(
                        max_length=200,
                        upload_to=parents.models.report_upload_path,
                        verbose_name="التقرير",
                    ),
                ),
                ("file_sha256", models.CharField(max_length=64, verbose_name="بصمة الملف")),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإنشاء"),
                ),
                ("expires_at", models.DateTimeField(verbose_name="ينتهي في")),
                (
                    "revoked_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="تاريخ الإلغاء"),
                ),
                (
                    "failed_attempts",
                    models.PositiveSmallIntegerField(default=0, verbose_name="المحاولات الخاطئة"),
                ),
                (
                    "first_opened_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="أول فتح"),
                ),
                (
                    "last_opened_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="آخر فتح"),
                ),
                (
                    "open_count",
                    models.PositiveIntegerField(default=0, verbose_name="مرات الفتح"),
                ),
                (
                    "batch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="links",
                        to="parents.parentreportbatch",
                        verbose_name="الدفعة",
                    ),
                ),
                (
                    "school",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="parent_report_links",
                        to="core.school",
                        verbose_name="المدرسة",
                    ),
                ),
                (
                    "student",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="parent_report_links",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="الطالب",
                    ),
                ),
            ],
            options={
                "verbose_name": "رابط تقرير ولي أمر",
                "verbose_name_plural": "روابط تقارير أولياء الأمور",
            },
        ),
        migrations.AddConstraint(
            model_name="parentreportbatch",
            constraint=models.UniqueConstraint(
                fields=("school", "title"), name="unique_parent_report_batch_title"
            ),
        ),
        migrations.AddConstraint(
            model_name="parentreportlink",
            constraint=models.UniqueConstraint(
                fields=("batch", "student"), name="unique_parent_report_link_student"
            ),
        ),
    ]
