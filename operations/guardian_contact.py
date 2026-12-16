"""
operations/guardian_contact.py — إخطارُ وليّ الأمر بغياب ابنه، بضغطةٍ من المشرف.

الدليلُ التنظيميّ 2026 (م 3.4.1.5، ص30): تُخطر إدارةُ المدرسة وليَّ الأمر بالغياب
**في اليوم نفسِه** هاتفيّاً ونصّيّاً، «فإن لم يردّ خلال يومين حُسب الغيابُ بلا
عذر». وقرارُ 2026-09-13: المشرفُ يسجّل «اتّصلتُ بوليّ الأمر» بضغطةٍ مع نتيجة
الاتّصال (ردّ / لم يردّ / سيُحضر عذراً). وقرارُ 2026-09-14: مهلةُ العذر تُعدّ من عودة
الطالب لا من الإخطار — فالإخطارُ سجلٌّ لا يحرّك المهلة.

فالسجلُّ هنا حقيقةٌ تُكتب لا تُحذف: من اتّصل، ومتى، وعن أيّ يومِ غياب، وبمَ
أجاب وليُّ الأمر. ومنه يُعرف في الكشف من غاب أمس ولم يُخطَر أهلُه بعد.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable

from django.db.models import Max
from django.utils import timezone

from core.models import ClassGroup, CustomUser, School, StudentEnrollment
from operations.models import GuardianContact, Session, StudentAttendance


class ContactError(ValueError):
    """رُفض التسجيلُ — والرسالةُ للمستخدم."""


def log_contact(
    *,
    student: CustomUser,
    school: School,
    absence_date: dt.date,
    outcome: str,
    by: CustomUser,
    note: str = "",
    channel: str = "phone",
    now: dt.datetime | None = None,
) -> GuardianContact:
    """يسجّل إخطارَ وليّ الأمر عن يومِ غيابٍ بعينه — والنتيجةُ من الثلاث."""
    if outcome not in dict(GuardianContact.OUTCOMES):
        raise ContactError("نتيجةُ الاتّصال: ردّ، أو لم يردّ، أو سيُحضر عذراً.")
    if channel not in dict(GuardianContact.CHANNELS):
        channel = "phone"
    # الإخطارُ عن غيابٍ مرصود: صفحةُ التصحيح كانت تملأ التاريخَ باليوم، فتسجّل ضغطةٌ
    # واحدةٌ «ردّ» ليومٍ حضره الطالب — والسجلُّ لا يُحذف.
    if not StudentAttendance.objects.filter(
        student=student, school=school, session__date=absence_date, status="absent"
    ).exists():
        raise ContactError(f"لا غيابَ مرصوداً لهذا الطالب يومَ {absence_date:%d/%m}.")
    return GuardianContact.objects.create(
        school=school,
        student=student,
        absence_date=absence_date,
        outcome=outcome,
        note=(note or "").strip()[:200],  # العمود نصٌّ مشفَّر فالحدّ هنا لا في القاعدة
        channel=channel,
        contacted_by=by,
        contacted_at=now or timezone.now(),
    )


def contacts_of(student: CustomUser, school: School, limit: int = 20) -> list[GuardianContact]:
    return list(
        GuardianContact.objects.filter(student=student, school=school)
        .select_related("contacted_by")
        .order_by("-contacted_at")[:limit]
    )


def last_session_dates(class_group_ids: Iterable, day: dt.date) -> dict:
    """آخرُ يومِ حصّةٍ (غيرِ ملغاة) قبل `day` لكل شعبةٍ، باستعلامٍ مجمَّعٍ واحد: `{class_group_id: date}`.

    الشعبةُ بلا حصّةٍ سابقةٍ لا تظهر في الناتج.
    """
    rows = (
        Session.objects.filter(class_group_id__in=list(class_group_ids), date__lt=day)
        .exclude(status="cancelled")
        .values("class_group_id")
        .annotate(last=Max("date"))
        .order_by()
    )
    return {row["class_group_id"]: row["last"] for row in rows}


def awaiting_contact(
    class_group: ClassGroup,
    day: dt.date,
    last_dates: dict | None = None,
) -> dict:
    """من غاب في آخر يومٍ دراسيٍّ قبل `day` ولم يُخطَر وليُّ أمره عنه: `{student_id: date}`.

    الغيابُ المعتبَر ما ثبّته الرصدُ «غائباً» بلا عذر؛ ومن أُخطر أهلُه عن ذلك اليوم
    يخرج من القائمة — نتيجةُ الاتّصال لا تهمّ هنا، فـ«لم يردّ» إخطارٌ أيضاً.

    `last_dates` من `last_session_dates` إن حُسبت لكل الشعب دفعةً واحدة، وإلا يُستعلم عنها هنا.
    """
    if last_dates is None:
        last_dates = last_session_dates([class_group.pk], day)
    last = last_dates.get(class_group.pk)
    if last is None:
        return {}
    # طلبةُ الشعبة اليوم لا طلبةُ حصصها فقط: من انتقل إليها بعده غابَ في شعبته القديمة،
    # وإخطارُ وليّه يرحل معه (D-201م) — وإلا لم تره الشعبتان.
    roster = StudentEnrollment.objects.filter(class_group=class_group).on_roll(day)
    absent = set(
        StudentAttendance.objects.filter(
            student_id__in=roster.values("student_id"),
            school=class_group.school,
            session__date=last,
            status="absent",
            excuse_type="",
        ).values_list("student_id", flat=True)
    )
    if not absent:
        return {}
    contacted = set(
        GuardianContact.objects.filter(
            student_id__in=absent, absence_date=last, school=class_group.school
        ).values_list("student_id", flat=True)
    )
    return dict.fromkeys(absent - contacted, last)
