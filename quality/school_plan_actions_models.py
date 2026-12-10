"""نموذجا «إجراءات الخطة» (W-20261210-001): صفُّ الإجراء وخانةُ الشهر.

الصفوف تحت `SchoolPlan` لا في محرّك الخطة التشغيلية. القيدان غير شرطيَّين لأنّ الاستيراد
يستعيد الصفَّ المحذوفَ ناعمًا ولا ينشئ غيرَه. `created_at` للإجراء هو «شهرُ أول إدخال» ولا يُعاد ضبطه.
"""

from __future__ import annotations

import uuid

from django.db import models

from core.models import CustomUser, School

from .school_plans_models import SchoolPlan
from .supervisor_followup_models import _SoftDeletable

NOT_RECORDED = ""
DONE = "done"
NOT_DONE = "not_done"
ONGOING = "ongoing"

MONTH_STATUS = [
    (NOT_RECORDED, "لم يُسجَّل"),
    (DONE, "تم"),
    (NOT_DONE, "لم يتم"),
    (ONGOING, "مستمر"),
]

NOTE_MAX = 300


class SchoolPlanAction(_SoftDeletable):
    """إجراءٌ واحدٌ من جدول المدير، مفتاحُه رقمُه داخل الخطة."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="+", verbose_name="المدرسة"
    )
    plan = models.ForeignKey(
        SchoolPlan, on_delete=models.CASCADE, related_name="action_rows", verbose_name="الخطة"
    )
    goal_seq = models.CharField(max_length=10, blank=True, verbose_name="م")
    goal_text = models.TextField(verbose_name="الهدف")
    number = models.CharField(max_length=20, verbose_name="رقم الإجراء")
    text = models.TextField(verbose_name="الإجراء")
    executor_text = models.CharField(max_length=200, verbose_name="المنفذ")
    executor_user = models.ForeignKey(
        CustomUser,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="school_plan_actions",
        verbose_name="الموظف المنفّذ",
    )
    timing_text = models.CharField(max_length=200, verbose_name="توقيت التنفيذ")
    indicator_text = models.TextField(blank=True, verbose_name="مؤشر التنفيذ")
    row_order = models.PositiveIntegerField(verbose_name="ترتيب الصف")

    class Meta:
        verbose_name = "إجراء خطة"
        verbose_name_plural = "إجراءات الخطط"
        ordering = ["row_order"]
        constraints = [
            models.UniqueConstraint(fields=["plan", "number"], name="uniq_schplan_action_number")
        ]

    def __str__(self) -> str:
        return f"{self.plan_id} #{self.number}"


class SchoolPlanActionMonth(_SoftDeletable):
    """خانةُ شهرٍ لإجراء: حالتُها وملاحظتُها (التسجيلُ في الطلب 2)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="+", verbose_name="المدرسة"
    )
    action = models.ForeignKey(
        SchoolPlanAction, on_delete=models.CASCADE, related_name="months", verbose_name="الإجراء"
    )
    month = models.DateField(verbose_name="الشهر")
    status = models.CharField(
        max_length=10, choices=MONTH_STATUS, default=NOT_RECORDED, blank=True, verbose_name="الحالة"
    )
    note = models.CharField(max_length=NOTE_MAX, blank=True, verbose_name="ملاحظة")

    class Meta:
        verbose_name = "شهر إجراء"
        verbose_name_plural = "أشهر الإجراءات"
        ordering = ["month"]
        constraints = [
            models.UniqueConstraint(fields=["action", "month"], name="uniq_schplan_action_month")
        ]

    def __str__(self) -> str:
        return f"{self.action_id} {self.month}"
