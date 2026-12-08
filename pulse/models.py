"""نماذجُ سؤال الأسبوع (PUL-01).

**الهويّة**: `PulseAnswer` و`PulseWeeklyMark` بلا أيّ علاقةٍ بالمستخدم وبلا أيّ حقل وقت
(لا `DateTimeField` ولا `auto_now`)؛ فلا يُرجَع من الجواب إلى صاحبه ولا إلى ساعة إرساله.
وكلُّها بمفتاحٍ أوّليٍّ عشوائيّ فلا يكشف التسلسلُ ترتيبَ الإرسال. وهي غيرُ مسجَّلةٍ في لوحة الإدارة.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from core.models import School

from .categories import CATEGORIES, CATEGORY_LABELS

CATEGORY_CHOICES = [(c, CATEGORY_LABELS[c]) for c in CATEGORIES]
NOTE_MAX = 200


class PulseConsent(models.Model):
    """موافقةٌ صريحةٌ واحدةٌ: الملاحظةُ الحرّة الاختياريّة والتذكيرُ الداخليّ («ذكّرني»)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.PROTECT, related_name="pulse_consents", verbose_name="المدرسة"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="pulse_consents",
        verbose_name="المستخدم",
    )
    remind = models.BooleanField(default=False, verbose_name="ذكّرني")
    disclosure_version = models.CharField(max_length=40, verbose_name="نسخة الإفصاح")
    consented_at = models.DateTimeField(verbose_name="وقت الموافقة")
    withdrawn_at = models.DateTimeField(null=True, blank=True, verbose_name="وقت السحب")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["school", "user"],
                condition=Q(withdrawn_at__isnull=True),
                name="pulse_one_active_consent",
            )
        ]


class PulseQuestion(models.Model):
    """سؤالُ أسبوعٍ بفئةٍ أو للجميع (الفئةُ الفارغة). لا نصوصَ حقيقيّةً في المستودع."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.PROTECT, related_name="pulse_questions", verbose_name="المدرسة"
    )
    week_start = models.DateField(verbose_name="أحدُ الأسبوع")
    category = models.CharField(
        max_length=20, choices=CATEGORY_CHOICES, blank=True, default="", verbose_name="الفئة"
    )
    text = models.CharField(max_length=200, verbose_name="نص السؤال")
    is_active = models.BooleanField(default=True, verbose_name="فعّال")


class PulseAnswer(models.Model):
    """جوابٌ مجهول: درجةٌ 1..5 وملاحظةٌ ≤ 200 — بلا مستخدمٍ ولا وقت."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.PROTECT, related_name="pulse_answers", verbose_name="المدرسة"
    )
    question = models.ForeignKey(
        PulseQuestion, on_delete=models.PROTECT, related_name="answers", verbose_name="السؤال"
    )
    week_start = models.DateField(verbose_name="أحدُ الأسبوع")
    #: فارغةٌ = بلا فئة (الإخفاءُ عند التخزين لفئةٍ دون MIN_GROUP أو سؤالِ الجميع).
    category = models.CharField(
        max_length=20, choices=CATEGORY_CHOICES, blank=True, default="", verbose_name="الفئة"
    )
    score = models.PositiveSmallIntegerField(verbose_name="الدرجة")
    note = models.CharField(max_length=NOTE_MAX, blank=True, default="", verbose_name="الملاحظة")

    class Meta:
        constraints = [
            models.CheckConstraint(  # type: ignore[call-arg]  # Django 5.1+: condition
                condition=Q(score__gte=1) & Q(score__lte=5), name="pulse_answer_score_1_5"
            )
        ]


class PulseWeeklyMark(models.Model):
    """بصمةٌ أسبوعيّةٌ (HMAC) تمنع التكرار دون ربطٍ بالمستخدم؛ بلا مستخدمٍ ولا وقت."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.PROTECT, related_name="pulse_marks", verbose_name="المدرسة"
    )
    week_start = models.DateField(verbose_name="أحدُ الأسبوع")
    fingerprint = models.CharField(max_length=64, verbose_name="البصمة")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["school", "week_start", "fingerprint"], name="pulse_one_mark_per_week"
            )
        ]
