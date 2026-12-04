"""نماذجُ «متابعات الوزارة»: المتابعةُ ومرفقاتُها وتوصياتُها (W-20261204-005).

الجداولُ الثلاثةُ تحمل `school` بنفسها لعزل الصفّ. اسمُ الزائر وصفتُه بياناتُ موظّفٍ وزاريّ
فلا يُكتبان في سجلٍّ ولا إشعار. و«متأخرة» تُحسب عند القراءة ولا تُخزَّن.
"""

from __future__ import annotations

import datetime as dt
import uuid

from django.db import models
from django.utils import timezone

from core.academic_calendar import default_academic_year
from core.models import CustomUser, School

from .ministry_followups_catalog import (
    BY_CODE,
    ENTITY_CHOICES,
    SUBJECT_TITLES,
    SUBJECTS,
    SUPERVISION_CODE,
)
from .supervisor_followup_models import _SoftDeletable

FOLLOW_TYPES = [
    ("field_visit", "زيارة ميدانية"),
    ("meeting", "اجتماع"),
    ("remote", "متابعة عن بُعد"),
]

OPEN = "open"
IN_PROGRESS = "in_progress"
DONE = "done"
RECOMMENDATION_STATUS = [(OPEN, "مفتوحة"), (IN_PROGRESS, "قيد التنفيذ"), (DONE, "منفّذة")]


class MinistryFollowUp(_SoftDeletable):
    """متابعةٌ واحدةٌ من جهةٍ وزاريّة."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="ministry_followups", verbose_name="المدرسة"
    )
    academic_year = models.CharField(
        max_length=9, default=default_academic_year, verbose_name="العام الدراسي"
    )
    entity_code = models.CharField(max_length=40, choices=ENTITY_CHOICES, verbose_name="الجهة")
    subject_code = models.CharField(
        max_length=30, choices=SUBJECTS, blank=True, verbose_name="المادة"
    )
    follow_date = models.DateField(verbose_name="تاريخ المتابعة")
    follow_type = models.CharField(max_length=15, choices=FOLLOW_TYPES, verbose_name="نوع المتابعة")
    visitor_name = models.CharField(max_length=120, verbose_name="اسم الزائر")
    visitor_title = models.CharField(max_length=120, blank=True, verbose_name="صفة الزائر")
    topic = models.CharField(max_length=200, verbose_name="الموضوع")
    notes_summary = models.TextField(blank=True, verbose_name="ملخّص الملاحظات")
    recorder = models.ForeignKey(
        CustomUser,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ministry_followups_recorded",
        verbose_name="المسجِّل",
    )

    class Meta:
        verbose_name = "متابعة وزارية"
        verbose_name_plural = "متابعات الوزارة"
        ordering = ["-follow_date", "-created_at"]
        indexes = [models.Index(fields=["school", "academic_year"], name="minfu_year_idx")]
        constraints = [
            models.CheckConstraint(  # type: ignore[call-arg]  # `condition` (Django 5.1+) غيرُ معروفٍ لـdjango-stubs 5.0
                condition=(
                    (models.Q(entity_code=SUPERVISION_CODE) & ~models.Q(subject_code=""))
                    | (~models.Q(entity_code=SUPERVISION_CODE) & models.Q(subject_code=""))
                ),
                name="minfu_subject_only_for_supervision",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.entity_code} {self.follow_date}"

    @property
    def section(self) -> str:
        return BY_CODE[self.entity_code].section

    @property
    def entity_title(self) -> str:
        return BY_CODE[self.entity_code].title

    @property
    def subject_title(self) -> str:
        return SUBJECT_TITLES.get(self.subject_code, "")


class MinistryFollowUpAttachment(_SoftDeletable):
    """تقريرُ الزيارة أو أحدُ مرفقاتها."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="+", verbose_name="المدرسة"
    )
    followup = models.ForeignKey(
        MinistryFollowUp,
        on_delete=models.CASCADE,
        related_name="attachments",
        verbose_name="المتابعة",
    )
    file = models.FileField(upload_to="ministry_followups/%Y/%m/", verbose_name="الملف")
    uploader = models.ForeignKey(
        CustomUser,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ministry_followup_files",
        verbose_name="الرافع",
    )
    uploaded_at = models.DateTimeField(default=timezone.now, verbose_name="وقت الرفع")

    class Meta:
        verbose_name = "مرفق متابعة وزارية"
        verbose_name_plural = "مرفقات المتابعات الوزارية"
        ordering = ["uploaded_at"]

    def __str__(self) -> str:
        return f"{self.followup_id} {self.pk}"


class MinistryRecommendation(_SoftDeletable):
    """توصيةٌ بمسؤولٍ وموعدٍ وحالةِ تنفيذ."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="+", verbose_name="المدرسة"
    )
    followup = models.ForeignKey(
        MinistryFollowUp,
        on_delete=models.CASCADE,
        related_name="recommendations",
        verbose_name="المتابعة",
    )
    text = models.TextField(verbose_name="نص التوصية")
    assignee = models.ForeignKey(
        CustomUser,
        on_delete=models.PROTECT,
        related_name="ministry_recommendations",
        verbose_name="المسؤول",
    )
    due_date = models.DateField(verbose_name="الموعد")
    status = models.CharField(
        max_length=15, choices=RECOMMENDATION_STATUS, default=OPEN, verbose_name="الحالة"
    )
    execution_note = models.TextField(blank=True, verbose_name="ملاحظة التنفيذ")
    evidence = models.FileField(
        upload_to="ministry_followups/%Y/%m/", blank=True, verbose_name="دليل التنفيذ"
    )
    closed_at = models.DateTimeField(null=True, blank=True, verbose_name="وقت الإغلاق")
    closed_by = models.ForeignKey(
        CustomUser,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ministry_recommendations_closed",
        verbose_name="من أغلق",
    )

    class Meta:
        verbose_name = "توصية وزارية"
        verbose_name_plural = "التوصيات الوزارية"
        ordering = ["due_date", "created_at"]
        indexes = [models.Index(fields=["school", "assignee"], name="minrec_assignee_idx")]

    def __str__(self) -> str:
        return f"{self.followup_id} {self.pk}"

    def is_overdue(self, today: dt.date | None = None) -> bool:
        return self.status != DONE and self.due_date < (today or timezone.localdate())

    @property
    def overdue(self) -> bool:
        return self.is_overdue()
