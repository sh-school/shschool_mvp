"""نماذجُ سجلّ الخطط المدرسية: الخطةُ ونسخُ ملفّها (W-20261204-004).

لا محتوى للخطة داخل المنصّة: ملفٌّ مرفوعٌ وحالةٌ واعتماد. الجدولان يحملان `school` لعزل الصفّ.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone

from core.academic_calendar import default_academic_year
from core.models import CustomUser, Department, School

from .school_plans_catalog import BY_CODE, CODE_CHOICES, DEPARTMENT_CODE
from .supervisor_followup_models import _SoftDeletable

NOT_UPLOADED = "not_uploaded"
UPLOADED = "uploaded"
APPROVED = "approved"
RETURNED = "returned"

PLAN_STATUS = [
    (NOT_UPLOADED, "لم تُرفع"),
    (UPLOADED, "بانتظار الاعتماد"),
    (APPROVED, "معتمدة"),
    (RETURNED, "مُعادة للتعديل"),
]

RETURN_REASON_MAX = 300


class SchoolPlan(_SoftDeletable):
    """خطةٌ واحدةٌ لعامٍ دراسيّ: صاحبُها وحالتُها ومراجعتُها."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="school_plans", verbose_name="المدرسة"
    )
    academic_year = models.CharField(
        max_length=9, default=default_academic_year, verbose_name="العام الدراسي"
    )
    code = models.CharField(max_length=40, choices=CODE_CHOICES, verbose_name="رمز الخطة")
    department = models.ForeignKey(
        Department,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="school_plans",
        verbose_name="القسم الأكاديمي",
    )
    owner = models.ForeignKey(
        CustomUser,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="school_plans_owned",
        verbose_name="صاحب الخطة",
    )
    status = models.CharField(
        max_length=15, choices=PLAN_STATUS, default=NOT_UPLOADED, verbose_name="الحالة"
    )
    reviewer = models.ForeignKey(
        CustomUser,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="school_plans_reviewed",
        verbose_name="المراجِع",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="وقت المراجعة")
    return_reason = models.CharField(
        max_length=RETURN_REASON_MAX, blank=True, verbose_name="سبب الإعادة"
    )

    class Meta:
        verbose_name = "خطة مدرسية"
        verbose_name_plural = "الخطط المدرسية"
        ordering = ["academic_year", "code"]
        indexes = [models.Index(fields=["school", "academic_year"], name="schplan_year_idx")]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "academic_year", "code", "department"],
                condition=models.Q(department__isnull=False),
                name="uniq_schplan_department",
            ),
            models.UniqueConstraint(
                fields=["school", "academic_year", "code"],
                condition=models.Q(department__isnull=True),
                name="uniq_schplan_single",
            ),
            models.CheckConstraint(  # type: ignore[call-arg]  # `condition` (Django 5.1+) غيرُ معروفٍ لـdjango-stubs 5.0
                condition=(
                    models.Q(code=DEPARTMENT_CODE, department__isnull=False)
                    | (~models.Q(code=DEPARTMENT_CODE) & models.Q(department__isnull=True))
                ),
                name="schplan_department_only_for_dept_code",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.academic_year}"

    @property
    def section(self) -> str:
        return BY_CODE[self.code].section

    @property
    def title(self) -> str:
        if self.code == DEPARTMENT_CODE and self.department is not None:
            return f"خطة قسم {self.department.name}"
        return BY_CODE[self.code].title


class SchoolPlanFile(_SoftDeletable):
    """نسخةٌ من ملف الخطة — القديمةُ تبقى سجلًّا ولا تُحذف عند رفع جديد."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="+", verbose_name="المدرسة"
    )
    plan = models.ForeignKey(
        SchoolPlan, on_delete=models.CASCADE, related_name="files", verbose_name="الخطة"
    )
    file = models.FileField(upload_to="school_plans/%Y/%m/", verbose_name="الملف")
    version = models.PositiveIntegerField(verbose_name="رقم النسخة")
    uploader = models.ForeignKey(
        CustomUser,
        null=True,
        on_delete=models.SET_NULL,
        related_name="school_plan_files",
        verbose_name="الرافع",
    )
    uploaded_at = models.DateTimeField(default=timezone.now, verbose_name="وقت الرفع")
    is_approved = models.BooleanField(default=False, verbose_name="النسخة المعتمدة")

    class Meta:
        verbose_name = "نسخة ملف خطة"
        verbose_name_plural = "نسخ ملفات الخطط"
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["plan", "version"], name="uniq_schplan_file_version")
        ]

    def __str__(self) -> str:
        return f"{self.plan_id} v{self.version}"
