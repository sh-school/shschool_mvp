"""تقاريرُ أولياء الأمور (W-20261129-001): دفعةُ ملفّات PDF ورابطٌ خاصٌّ لكلّ طالبٍ يفتح تقريرَه بلا حساب.

الرمزُ عشوائيٌّ طويلٌ لا يحمل اسماً ولا رقماً. ويُحفظ كما هو لأنّ ملفَّ Excel يُعاد توليدُه عند الطلب ويحتاج الرابطَ نفسَه.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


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
    #: شهرُ التقرير في نصّ الرسالة؛ الفارغُ دفعةٌ رُفعت قبل الحقل (نوفمبر 2026).
    report_month = models.DateField(null=True, blank=True, verbose_name="شهر التقرير")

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


class MonthlyReportCycle(models.Model):
    """دورةُ رصد التقرير الشهري (W-20261129-003): شهرٌ وسطرُ فترةٍ وموعدُ إغلاق."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        "core.School",
        on_delete=models.CASCADE,
        related_name="monthly_report_cycles",
        verbose_name="المدرسة",
    )
    month = models.DateField(verbose_name="الشهر")
    period_line = models.CharField(max_length=160, verbose_name="سطر الفترة")
    closes_at = models.DateTimeField(verbose_name="موعد الإغلاق")
    closed_at = models.DateTimeField(null=True, blank=True, verbose_name="أُغلقت في")
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="فتحها",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإنشاء")
    approved_at = models.DateTimeField(null=True, blank=True, verbose_name="اعتُمدت في")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="اعتمدها",
    )
    batch = models.ForeignKey(
        ParentReportBatch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="monthly_cycles",
        verbose_name="دفعة الروابط",
    )
    generated_at = models.DateTimeField(null=True, blank=True, verbose_name="اكتمل التوليد في")
    failed_count = models.PositiveIntegerField(default=0, verbose_name="تقارير تعذّر توليدها")

    class Meta:
        verbose_name = "دورة التقرير الشهري"
        verbose_name_plural = "دورات التقرير الشهري"
        ordering = ["-month"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "month"], name="unique_monthly_report_cycle_month"
            )
        ]

    def __str__(self) -> str:
        return f"التقرير الشهري {self.month:%Y-%m}"

    @property
    def is_open(self) -> bool:
        """مفتوحةٌ ما لم تُغلَق يدويّاً ولم يحلّ موعدُ إغلاقها."""
        return self.closed_at is None and self.closes_at > timezone.now()


class MonthlyReportEntry(models.Model):
    """سطرُ طالبٍ في مادّةٍ ضمن دورة. الخانةُ الفارغةُ تعني أنّ المعلّمَ لم يُدخلها."""

    ACADEMIC = [
        ("excellent", "ممتاز"),
        ("very_good", "جيد جدا"),
        ("good", "جيد"),
        ("fair", "مقبول"),
        ("weak", "ضعيف"),
    ]
    BEHAVIOR = [
        ("committed_active", "ملتزم ومشارك"),
        ("committed_passive", "ملتزم وغير مشارك"),
        ("uncommitted_sometimes", "غير ملتزم ويشارك أحيانا"),
        ("uncommitted_passive", "غير ملتزم وغير مشارك"),
    ]
    NOTES = [
        ("inattention", "تكرار عدم الانتباه"),
        ("sleeping", "نوم متكرر"),
        ("no_tools", "تكرار عدم إحضار الأدوات"),
        ("interrupting", "مقاطعة مستمرة"),
        ("absent", "غياب دائم"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        "core.School",
        on_delete=models.CASCADE,
        related_name="monthly_report_entries",
        verbose_name="المدرسة",
    )
    cycle = models.ForeignKey(
        MonthlyReportCycle,
        on_delete=models.CASCADE,
        related_name="entries",
        verbose_name="الدورة",
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="monthly_report_entries",
        verbose_name="الطالب",
    )
    class_group = models.ForeignKey(
        "core.ClassGroup", on_delete=models.CASCADE, related_name="+", verbose_name="الشعبة"
    )
    subject = models.ForeignKey(
        "operations.Subject", on_delete=models.CASCADE, related_name="+", verbose_name="المادة"
    )
    academic = models.CharField(
        max_length=12,
        choices=ACADEMIC,
        blank=True,
        default="",
        verbose_name="المستوى الأكاديمي",
    )
    behavior = models.CharField(
        max_length=24,
        choices=BEHAVIOR,
        blank=True,
        default="",
        verbose_name="المستوى السلوكي",
    )
    notes = models.JSONField(default=list, blank=True, verbose_name="الملاحظات")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="آخر من عدّل",
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخر تعديل")

    class Meta:
        verbose_name = "سطر التقرير الشهري"
        verbose_name_plural = "سطور التقرير الشهري"
        constraints = [
            models.UniqueConstraint(
                fields=["cycle", "student", "class_group", "subject"],
                name="unique_monthly_report_entry",
            )
        ]

    def __str__(self) -> str:
        # بلا اسمٍ: التمثيلُ النصّيّ يصل السجلّات.
        return f"سطر تقرير شهري {self.pk}"
