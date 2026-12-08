"""خدماتُ سؤال الأسبوع (PUL-01): الموافقة، والجوابُ المجهول، ومحو الملاحظات.

لا تُكتب هنا صلةٌ بين مستخدمٍ وجواب: لا `AuditLog` ولا سجلّ؛ والبصمةُ HMAC لا تحوي معرّفَ المستخدم.
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import date, datetime, timedelta
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .categories import EXCLUDED_ROLES, MIN_GROUP, category_for, category_size
from .models import NOTE_MAX, PulseAnswer, PulseConsent, PulseQuestion, PulseWeeklyMark

#: أيّامُ بقاء الملاحظة بعد أسبوع الجواب.
NOTE_RETENTION_DAYS = 90


def week_start_of(day: date) -> date:
    """أحدُ الأسبوع الذي يقع فيه اليوم (الأسبوعُ يبدأ الأحد)."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


def fingerprint_for(user: Any, week_start: date) -> str:
    """HMAC-SHA256 لـ`user.pk:week_start` بمفتاح الإعدادات؛ يُرفض المفتاحُ الفارغ."""
    key = str(getattr(settings, "PULSE_FINGERPRINT_KEY", "") or "")
    if not key:
        raise ValidationError("مفتاح بصمة سؤال الأسبوع غير مضبوط.")
    message = f"{user.pk}:{week_start}".encode()
    return hmac.new(key.encode(), message, hashlib.sha256).hexdigest()


def give_consent(user: Any, *, remind: bool, disclosure_version: str) -> PulseConsent:
    """موافقةٌ نشطةٌ واحدةٌ: تُحدَّث إن وُجدت وإلّا تُنشأ."""
    school = user.school
    if school is None:
        raise ValidationError("لا مدرسة للمستخدم.")
    with transaction.atomic():
        consent = PulseConsent.objects.filter(
            school=school, user=user, withdrawn_at__isnull=True
        ).first()
        if consent is None:
            return PulseConsent.objects.create(
                school=school,
                user=user,
                remind=remind,
                disclosure_version=disclosure_version,
                consented_at=timezone.now(),
            )
        consent.remind = remind
        consent.disclosure_version = disclosure_version
        consent.save(update_fields=["remind", "disclosure_version"])
        return consent


def withdraw_consent(user: Any) -> int:
    """يسحب الموافقة النشطة؛ يُعيد عددَ ما سُحب."""
    return PulseConsent.objects.filter(
        school=user.school, user=user, withdrawn_at__isnull=True
    ).update(withdrawn_at=timezone.now())


def storage_category(user: Any, question: PulseQuestion) -> str:
    """الفئةُ التي يُخزَّن بها الجواب — الإخفاءُ عند التخزين لفئةٍ دون `MIN_GROUP`.

    فئةٌ صغيرةٌ يُرفض سؤالُها المخصَّص (السؤالُ نفسُه يكشفها)، ويُخزَّن جوابُها عن سؤال الجميع بلا فئة.
    """
    category = category_for(user)
    if category is None:
        raise ValidationError("دورك غير مشمول بسؤال الأسبوع.")
    if category_size(user.school, category) < MIN_GROUP:
        if question.category:
            raise ValidationError("عددُ فئتك دون الحدّ الأدنى لهذا السؤال.")
        return ""
    return category


def _check_inputs(score: int, note: str) -> None:
    if not isinstance(score, int) or isinstance(score, bool) or not 1 <= score <= 5:
        raise ValidationError("الدرجة من 1 إلى 5.")
    if len(note) > NOTE_MAX:
        raise ValidationError(f"الملاحظة {NOTE_MAX} حرفًا على الأكثر.")


def _check_question(user: Any, question: PulseQuestion, today: date) -> None:
    if not question.is_active or question.school_id != user.school.pk:
        raise ValidationError("السؤال غير متاح.")
    if question.week_start != week_start_of(today):
        raise ValidationError("السؤال ليس لهذا الأسبوع.")
    if question.category and question.category != category_for(user):
        raise ValidationError("السؤال ليس لفئتك.")


def submit_answer(
    user: Any,
    question: PulseQuestion,
    *,
    score: int,
    note: str = "",
    today: date | None = None,
) -> PulseAnswer:
    """جوابٌ مجهولٌ واحدٌ في الأسبوع؛ تُنشأ الإجابةُ والبصمةُ معًا في معاملةٍ واحدة."""
    if not getattr(settings, "PULSE_ENABLED", False):
        raise ValidationError("سؤال الأسبوع غير مفعّل.")
    school = user.school
    if school is None or user.role in EXCLUDED_ROLES or category_for(user) is None:
        raise ValidationError("دورك غير مشمول بسؤال الأسبوع.")
    today = today or timezone.localdate()
    week = week_start_of(today)
    mark = fingerprint_for(user, week)
    _check_inputs(score, note)
    _check_question(user, question, today)
    with transaction.atomic():
        if not PulseConsent.objects.filter(
            school=school, user=user, withdrawn_at__isnull=True
        ).exists():
            raise ValidationError("لا موافقة نشطة على سؤال الأسبوع.")
        category = storage_category(user, question)
        _, created = PulseWeeklyMark.objects.get_or_create(
            school=school, week_start=week, fingerprint=mark
        )
        if not created:
            raise ValidationError("أجبتَ عن سؤال هذا الأسبوع.")
        return PulseAnswer.objects.create(
            school=school,
            question=question,
            week_start=week,
            category=category,
            score=score,
            note=note,
        )


def cleanup(today: date | datetime) -> int:
    """يمحو الملاحظة (تصير "") لكلّ جوابٍ مضى على أسبوعه 90 يومًا؛ متكرّرةُ الأثر."""
    day = today.date() if isinstance(today, datetime) else today
    cutoff = day - timedelta(days=NOTE_RETENTION_DAYS)
    return PulseAnswer.objects.filter(week_start__lte=cutoff).exclude(note="").update(note="")
