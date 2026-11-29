"""تقاريرُ أولياء الأمور (W-20261129-001): دفعةُ ملفّات PDF ورابطٌ خاصٌّ لكلّ طالبٍ يفتح تقريرَه بلا حساب.

الرمزُ عشوائيٌّ طويلٌ لا يحمل اسماً ولا رقماً. ويُحفظ كما هو لأنّ ملفَّ Excel يُعاد توليدُه عند الطلب ويحتاج الرابطَ نفسَه.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


def report_upload_path(instance: models.Model, filename: str) -> str:
    """اسمٌ عشوائيّ في التخزين الخاصّ — اسمُ الملفّ الأصليّ رقمٌ شخصيّ فلا يُحفظ."""
    return f"parent_reports/{uuid.uuid4().hex}.pdf"


class ParentReportBatch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        "core.School",
        on_delete=models.CASCADE,
        related_name="parent_report_batches",
        verbose_name="المدرسة",
    )
    title = models.CharField(max_length=120, verbose_name="عنوان الدفعة")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="رفعها",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإنشاء")
    revoked_at = models.DateTimeField(null=True, blank=True, verbose_name="تاريخ الإلغاء")

    class Meta:
        verbose_name = "دفعة تقارير أولياء الأمور"
        verbose_name_plural = "دفعات تقارير أولياء الأمور"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "title"], name="unique_parent_report_batch_title"
            )
        ]

    def __str__(self) -> str:
        return self.title


class ParentReportLink(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        "core.School",
        on_delete=models.CASCADE,
        related_name="parent_report_links",
        verbose_name="المدرسة",
    )
    batch = models.ForeignKey(
        ParentReportBatch, on_delete=models.CASCADE, related_name="links", verbose_name="الدفعة"
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="parent_report_links",
        verbose_name="الطالب",
    )
    token = models.CharField(max_length=64, unique=True, verbose_name="رمز الرابط")
    file = models.FileField(upload_to=report_upload_path, max_length=200, verbose_name="التقرير")
    file_sha256 = models.CharField(max_length=64, verbose_name="بصمة الملف")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإنشاء")
    expires_at = models.DateTimeField(verbose_name="ينتهي في")
    revoked_at = models.DateTimeField(null=True, blank=True, verbose_name="تاريخ الإلغاء")
    failed_attempts = models.PositiveSmallIntegerField(default=0, verbose_name="المحاولات الخاطئة")
    first_opened_at = models.DateTimeField(null=True, blank=True, verbose_name="أول فتح")
    last_opened_at = models.DateTimeField(null=True, blank=True, verbose_name="آخر فتح")
    open_count = models.PositiveIntegerField(default=0, verbose_name="مرات الفتح")

    class Meta:
        verbose_name = "رابط تقرير ولي أمر"
        verbose_name_plural = "روابط تقارير أولياء الأمور"
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "student"], name="unique_parent_report_link_student"
            )
        ]

    def __str__(self) -> str:
        # بلا اسمٍ ولا رمز: التمثيلُ النصّيّ يصل سجلَّ التدقيق والسجلّات.
        return f"رابط تقرير {self.pk}"
