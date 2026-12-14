"""
operations/excuses.py — تحويلُ الغياب «بلا عذر» إلى «بعذرٍ مقبول».

الدليلُ التنظيميّ 2026:

- **م 3.4.1.4 (ص29)**: الأعذارُ المقبولةُ **خمسةٌ بقائمةٍ مغلقة** — مرضٌ بتقريرٍ طبّيّ
  (خلال يومين من العودة)، ووفاةٌ في القرابة الأولى، وظرفٌ عائليٌّ طارئٌ بكتابٍ
  رسميّ، وتمثيلُ الدولة في لقاءٍ خارجيّ، ومواعيدُ المحاكم والهيئات (ومقابلاتُ
  الثاني عشر). «وكلُّ ما عدا ذلك غيابٌ بدون عذر».

وقرارُ 2026-09-14: **المهلةُ يومان دراسيّان من عودة الطالب** لا من الإخطار — طالبٌ أُجريت
له عمليّةٌ فغاب أسبوعاً يُخطَر أهلُه في أوّل يوم، ويأتي العذرُ بعد عودته. فالمشرفُ يقبل
العذرَ ما دام الطالبُ لم يعد أو لم يمضِ يوما عودته، ومن بعدها **يرسله للنائب الإداريّ**
فيُحفظ «بانتظار النائب» حتى يقبله بسببٍ أو يرفضه بسبب (قدرةُ `wings.excuse_after_deadline`).

القرارُ واحدٌ (`AbsenceExcuse`) يغطّي كلَّ حصص الغياب بلا عذرٍ في مدّته، ويُكتب
نوعُه على كلّ صفٍّ لأنّ `absence_standing` يقرأ `excuse_type` — فيُسقط العذرُ
اليومَ من عدّ الحرمان. والصورةُ تُحفظ JPEG مصغّراً بلا بياناتٍ مخفيّة
(`core/photo_privacy.py`). وكلُّ قبولٍ ورفضٍ وإلغاءٍ في سجلّ المراجعة.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.utils import timezone

from core.models import AuditLog, CustomUser, School
from core.photo_privacy import clean_photo
from core.validators import FileTypeValidator
from operations.models import AbsenceExcuse, StudentAttendance
from operations.school_days import SchoolDays, student_grade

#: القائمةُ المغلقة — بترتيب النصّ.
CLOSED_LIST = ("medical", "bereavement", "family", "state_representation", "official")

#: ما يشترط النصُّ مستندَه — والوفاةُ ببيانٍ لا بمستند.
NEEDS_DOCUMENT = {
    "medical": "التقريرُ الطبّيّ",
    "family": "الكتابُ الرسميّ",
    "state_representation": "خطابُ الجهة",
    "official": "إثباتُ الموعد",
}

#: المهلةُ يومان **دراسيّان** بعد يوم عودة الطالب (قرارا 2026-09-14) — فالجمعةُ والسبتُ
#: وإجازاتُ تقويم الوزارة لا تُحسب على وليّ الأمر.
GRACE_DAYS = 2

#: ما يُعدّ عودةً: أوّلُ حصّةٍ حضرها بعد الغياب، ولو متأخّراً.
RETURNED = ("present", "late")


class ExcuseError(ValueError):
    """رُفض العذرُ — والرسالةُ للمستخدم."""


def kinds() -> list[tuple[str, str, str]]:
    """(المفتاح، الاسم، المستندُ المطلوب أو فارغ) — لبناء القائمة في الشاشة."""
    labels = dict(StudentAttendance.EXCUSE)
    return [(k, labels[k], NEEDS_DOCUMENT.get(k, "")) for k in CLOSED_LIST]


def _grace_after(school: School, back: dt.date, grade: str | None = None) -> dt.date:
    """ثاني يومٍ دراسيٍّ بعد يوم العودة — بقاعدة `SchoolDays.grace_after` الواحدة، لا حلقةٍ
    تستعلم عن كلّ يومٍ على حدة (كانت هنا قبل توحيدها مع `absence_file._SchoolDays`).

    و`grade` يضيّق الإجازاتِ إلى نطاق صفّ الطالب — إجازةُ الثاني عشر وحده لا تُخطئ مهلةَ
    طالبٍ في السابع.
    """
    window = SchoolDays(school, back, back + dt.timedelta(days=60), grade)
    return window.grace_after(back, GRACE_DAYS)


def return_day(school: School, student: CustomUser, absence_day: dt.date) -> dt.date | None:
    """يومُ عودة الطالب بعد غيابه في `absence_day` — أوّلُ يومٍ حضر فيه حصّةً منذ ذلك اليوم.

    ويُعدّ اليومُ نفسُه إن حضر فيه بعضَ حصصه: جاء المدرسةَ ذلك اليوم فبدأت مهلتُه منه.
    ولا شيء إن لم يعد بعد.
    """
    day: dt.date | None = (
        StudentAttendance.objects.filter(
            student=student, school=school, session__date__gte=absence_day, status__in=RETURNED
        )
        .order_by("session__date")
        .values_list("session__date", flat=True)
        .first()
    )
    return day


def deadline_of(school: School, student: CustomUser, absence_day: dt.date) -> dt.date | None:
    """آخرُ يومٍ يقبل فيه المشرفُ عذرَ غياب `absence_day`: ثاني يومٍ دراسيٍّ بعد العودة.

    ولا مهلةَ لمن لم يعد: يُعيد لا شيء، والعذرُ مقبولٌ عند المشرف حتى يعود ويمضي يوماه.
    """
    back = return_day(school, student, absence_day)
    return None if back is None else _grace_after(school, back, student_grade(student, school))


def first_late_day(
    school: School, student: CustomUser, absent_days: Iterable[dt.date], today: dt.date
) -> tuple[dt.date, dt.date] | None:
    """أقدمُ يومِ غيابٍ في القائمة انقضت مهلتُه، وآخرُ يومٍ كان فيها — أو لا شيء.

    المهلةُ تُحسب لكلّ يومِ غيابٍ **فعليّ** بعودته هو، لا لتاريخٍ يكتبه المستخدم: مدّةٌ تمتدّ
    إلى اليوم، أو تجمع غياباً قديماً وغياباً جارياً، لا تُسقط مهلةَ الغياب القديم.
    """
    days = sorted(set(absent_days))
    if not days:
        return None
    attended = sorted(
        set(
            StudentAttendance.objects.filter(
                student=student, school=school, session__date__gte=days[0], status__in=RETURNED
            ).values_list("session__date", flat=True)
        )
    )
    grade = student_grade(student, school)
    closes: dict[dt.date, dt.date] = {}
    for day in days:
        back = next((a for a in attended if a >= day), None)
        if back is None:
            return None  # لم يعد بعد هذا اليوم — ولا بعد ما يليه
        if back not in closes:
            closes[back] = _grace_after(school, back, grade)
        if today > closes[back]:
            return day, closes[back]
    return None


def is_after_deadline(
    school: School, student: CustomUser, absence_day: dt.date, today: dt.date
) -> bool:
    return first_late_day(school, student, [absence_day], today) is not None


def _audit(
    by: CustomUser,
    school: School,
    action: str,
    excuse: AbsenceExcuse,
    changes: dict,
    *,
    ip: str | None = None,
) -> None:
    AuditLog.objects.create(
        user=by,
        school=school,
        action=action,
        model_name="other",
        object_id=str(excuse.pk),
        object_repr=f"عذرُ غياب: {excuse}"[:300],
        changes=changes,
        ip_address=ip,
    )


@transaction.atomic
def grant_excuse(
    *,
    student: CustomUser,
    school: School,
    date_from: dt.date,
    date_to: dt.date,
    kind: str,
    notes: str = "",
    document: UploadedFile | None = None,
    by: CustomUser,
    today: dt.date | None = None,
    may_override: bool = False,
    override_reason: str = "",
    forward_if_late: bool = False,
    ip: str | None = None,
    applicant_name: str = "",
    applicant_relation: str = "",
    applicant_phone: str = "",
    letter_date: dt.date | None = None,
    pledge_accepted: bool = False,
) -> AbsenceExcuse:
    """يقبل عذراً من القائمة المغلقة لغياب `student` بين التاريخين — ويكتبه على صفوفه.

    وبعد المهلة: من يملك القبولَ بعدها (`may_override`) يقبله بسبب، ومن لا يملكه يُحفظ
    عذرُه «بانتظار النائب» إن طلب ذلك (`forward_if_late`) — ولا يمسّ الصفوف.

    يرفع `ExcuseError` برسالةٍ للمستخدم إن خالف القائمةَ أو المستندَ أو المهلةَ أو
    لم يجد غياباً بلا عذرٍ في المدّة.

    وبيانات «كتاب التماس العذر» (نموذج 04) اختياريّةٌ للعذر المسجَّل بيد الموظّف؛ فإن جاءت
    بإقرار التعهّد فالاسمُ والصلةُ والتاريخُ شرطٌ، فلا تعهّدَ بلا من تعهّد (`_applicant`).
    """
    today = today or timezone.localdate()
    notes = (notes or "").strip()
    override_reason = (override_reason or "").strip()
    applicant = _applicant(
        applicant_name, applicant_relation, applicant_phone, letter_date, pledge_accepted, today
    )

    if kind not in CLOSED_LIST:
        raise ExcuseError("العذرُ من القائمة المغلقة في الدليل (م 3.4.1.4) وحدَها.")
    if date_from > date_to:
        raise ExcuseError("تاريخُ البداية بعد النهاية.")
    if kind in NEEDS_DOCUMENT and not document:
        raise ExcuseError(f"{NEEDS_DOCUMENT[kind]} مطلوبٌ لهذا العذر.")
    if kind == "bereavement" and not notes:
        raise ExcuseError("اكتب صلةَ القرابة (الدرجةُ الأولى وحدَها).")
    if document:
        # النوعُ والحجمُ كما على حقل النموذج — `create` لا يشغّل المدقّقات وحدَه.
        FileTypeValidator(allowed_types="excuse", max_size_mb=10)(document)  # type: ignore[no-untyped-call]
        # والصورةُ تُحفظ JPEG مصغّراً بلا إحداثيّاتٍ ولا تاريخٍ ولا جهاز.
        document = clean_photo(document)  # type: ignore[assignment]

    rows = StudentAttendance.objects.filter(
        student=student,
        school=school,
        status="absent",
        excuse_type="",
        session__date__gte=date_from,
        session__date__lte=date_to,
    )
    if not rows.exists():
        raise ExcuseError("لا غيابَ بلا عذرٍ لهذا الطالب في هذه المدّة.")

    if _awaiting_vice(student, school, date_from, date_to):
        raise ExcuseError("عذرٌ لهذه المدّة ينتظر النائبَ الإداريّ — يقرّره من صفحة الأعذار المنتظرة.")
    overdue = first_late_day(school, student, rows.values_list("session__date", flat=True), today)
    late = overdue is not None
    decided = late and may_override and bool(override_reason)
    forward = late and not decided and forward_if_late
    if late and not decided and not forward:
        if may_override:
            raise ExcuseError("اكتب سببَ القبول بعد المهلة.")
        assert overdue is not None
        raise ExcuseError(
            f"انقضت مهلةُ غياب {overdue[0]:%d/%m} (يومان من عودته، حتى {overdue[1]:%d/%m}) — "
            "أرسله للنائب الإداريّ."
        )

    excuse = AbsenceExcuse.objects.create(
        school=school,
        student=student,
        date_from=date_from,
        date_to=date_to,
        kind=kind,
        notes=notes,
        document=document,
        granted_by=by,
        status="pending" if forward else "accepted",
        after_deadline=late,
        override_reason=override_reason if decided else "",
        reviewed_by=by if decided else None,
        reviewed_at=timezone.now() if decided else None,
        **applicant,
    )
    covered = 0 if forward else rows.update(excuse=excuse, excuse_type=kind)
    _audit(
        by,
        school,
        "create",
        excuse,
        {
            "kind": kind,
            "status": excuse.status,
            "from": date_from.isoformat(),
            "to": date_to.isoformat(),
            "rows": covered,
            "after_deadline": late,
            "has_override_reason": bool(excuse.override_reason),
            "document": bool(document),
            # من التمس العذر وأقرّ بالتعهّد: الصلةُ والإقرارُ وحدَهما، لا اسمٌ ولا هاتف.
            "applicant_relation": excuse.applicant_relation,
            "pledge_accepted": excuse.pledge_accepted,
        },
        ip=ip,
    )
    return excuse


#: أقصى أطوال بيانات مقدّم الطلب: اسمُه وصلتُه بحدّ حقليهما في النموذج، والهاتفُ رقماً دوليّاً.
APPLICANT_NAME_MAX = 150
APPLICANT_RELATION_MAX = 40
APPLICANT_PHONE_MAX = 20


def _applicant(
    name: str,
    relation: str,
    phone: str,
    letter_date: dt.date | None,
    pledge: bool,
    today: dt.date,
) -> dict:
    """بيانات مقدّم الطلب منقّاةً — وارداتُ نموذج 04: الاسم والصلة والهاتف وتاريخ الكتاب والتعهّد."""
    # الأطوالُ بحدود الحقول قبل الحفظ (حكمُ 0104): لا خطأَ قاعدةٍ ولا قيمةٌ مبتورةٌ بصمت.
    name = (name or "").strip()[:APPLICANT_NAME_MAX]
    relation = (relation or "").strip()[:APPLICANT_RELATION_MAX]
    phone = "".join(ch for ch in (phone or "") if ch.isdigit() or ch == "+")
    if len(phone) > APPLICANT_PHONE_MAX:
        raise ExcuseError("رقمُ الهاتف أطولُ من المسموح.")
    if phone and not getattr(settings, "FERNET_KEY", ""):
        # لا يُخزَّن هاتفٌ نصّاً خامّاً أبداً: غيابُ المفتاح يرفضه برسالةٍ مضبوطة، والعذرُ بلا هاتفٍ سليم.
        raise ExcuseError("تعذّر حفظُ رقم الهاتف الآن؛ سجّل العذرَ بلا هاتفٍ أو أبلغ المسؤول.")
    if pledge and not (name and relation and letter_date):
        raise ExcuseError("إقرارُ التعهّد يلزمه اسمُ مقدّم الطلب وصلتُه وتاريخُ الكتاب.")
    if letter_date and letter_date > today:
        raise ExcuseError("تاريخُ الكتاب بعد اليوم.")
    return {
        "applicant_name": name,
        "applicant_relation": relation,
        "applicant_phone": phone,
        "letter_date": letter_date,
        "pledge_accepted": pledge,
    }


def check_applicant_input(
    *, applicant_name: str, applicant_relation: str, applicant_phone: str
) -> None:
    """يرفض مدخلَ مقدّم الطلب كما يرفضه حقلُه في النموذج، بدل قصٍّ صامتٍ أو هاتفٍ فارغٍ بلا خبر.

    الخدمةُ نفسُها تقصّ الأطوال لمن يمرّر من غير العرض (`_applicant`)، أمّا مَن يُرسل النموذجَ فيُبلَّغ.
    ولا تُكتب قيمُ الحقول في الرسالة: الهاتفُ بيانٌ شخصيّ.
    """
    name = (applicant_name or "").strip()
    relation = (applicant_relation or "").strip()
    phone = (applicant_phone or "").strip()
    if len(name) > APPLICANT_NAME_MAX:
        raise ExcuseError(f"اسمُ مقدّم الطلب أطولُ من {APPLICANT_NAME_MAX} حرفاً.")
    if len(relation) > APPLICANT_RELATION_MAX:
        raise ExcuseError(f"صلةُ القرابة أطولُ من {APPLICANT_RELATION_MAX} حرفاً.")
    if len(phone) > APPLICANT_PHONE_MAX:
        raise ExcuseError("رقمُ الهاتف أطولُ من المسموح.")
    if phone and not any(ch.isdigit() for ch in phone):
        raise ExcuseError("رقمُ الهاتف غيرُ صالح — اكتبه بالأرقام.")


#: ترتيبُ مراحل التنفيذ بعد القبول (نموذج 04): الداخليُّ ثمّ الوطنيُّ ثمّ المتابعةُ والتدقيق.
STAGE_KEYS = tuple(key for key, _ in AbsenceExcuse.STAGES)


@transaction.atomic
def record_stage(
    excuse: AbsenceExcuse, stage: str, *, by: CustomUser, ip: str | None = None
) -> AbsenceExcuse:
    """يسجّل مرحلةَ تنفيذٍ على عذرٍ مقبول بمنفّذها وتاريخها — بالترتيب ومرّةً واحدة.

    «عند القبول فقط — استخدام فريق شؤون الطلاب»: لا مرحلةَ على عذرٍ معلَّقٍ أو مرفوض،
    ولا الوطنيُّ قبل الداخليّ ولا المتابعةُ قبل الوطنيّ. وكلُّ تسجيلٍ في سجلّ المراجعة.
    """
    if stage not in STAGE_KEYS:
        raise ExcuseError("مرحلةٌ غيرُ معروفة.")
    excuse = AbsenceExcuse.objects.select_for_update().get(pk=excuse.pk)
    if excuse.status != "accepted":
        raise ExcuseError("مراحلُ التنفيذ بعد قبول العذر فقط.")
    if getattr(excuse, f"stage_{stage}_at"):
        raise ExcuseError("سُجّلت هذه المرحلةُ من قبل.")
    index = STAGE_KEYS.index(stage)
    if index and not getattr(excuse, f"stage_{STAGE_KEYS[index - 1]}_at"):
        raise ExcuseError("سجّل المرحلةَ التي قبلها أوّلاً.")
    now = timezone.now()
    setattr(excuse, f"stage_{stage}_by", by)
    setattr(excuse, f"stage_{stage}_at", now)
    excuse.save(update_fields=[f"stage_{stage}_by", f"stage_{stage}_at"])
    _audit(by, excuse.school, "update", excuse, {"stage": stage, "at": now.isoformat()}, ip=ip)
    return excuse


def _awaiting_vice(
    student: CustomUser, school: School, date_from: dt.date, date_to: dt.date
) -> bool:
    return AbsenceExcuse.objects.filter(
        student=student,
        school=school,
        status="pending",
        date_from__lte=date_to,
        date_to__gte=date_from,
    ).exists()


def pending_for_vice(school: School) -> list[AbsenceExcuse]:
    """الأعذارُ المرسلةُ للنائب الإداريّ — الأقدمُ أوّلاً."""
    return list(
        AbsenceExcuse.objects.filter(school=school, status="pending")
        .select_related("student", "granted_by")
        .order_by("granted_at")
    )


#: بيانُ الاقتراح الآتي من العيادة: عبارةٌ ثابتةٌ بلا سببٍ صحّيٍّ ولا تشخيص (W-20261020-041).
CLINIC_PROPOSAL_NOTE = "اقتراح من العيادة المدرسية — يُراجَع المستند الطبّي"


@transaction.atomic
def propose_medical_excuse_from_clinic(
    *, student: CustomUser, school: School, day: dt.date, by: CustomUser
) -> AbsenceExcuse | None:
    """اقتراحُ عذرٍ طبّيٍّ لغياب `day` من زيارة عيادةٍ — حالةٌ «بانتظار النائب» في المسار القائم.

    لا يمسّ الحضورَ (`covered` صفرٌ كما في العذر المُرسَل للنائب) ولا يحمل سبباً صحّيّاً؛
    وقرارُ القبول أو الرفض يبقى في `approve_excuse`/`reject_excuse` بيد صاحب القدرة.
    يُعيد None إن لم يكن للطالب غيابٌ بلا عذرٍ في اليوم أو كان عذرٌ ينتظر في المدّة نفسها.
    """
    has_absence = StudentAttendance.objects.filter(
        student=student,
        school=school,
        status="absent",
        excuse_type="",
        session__date=day,
    ).exists()
    if not has_absence or _awaiting_vice(student, school, day, day):
        return None
    excuse = AbsenceExcuse.objects.create(
        school=school,
        student=student,
        date_from=day,
        date_to=day,
        kind="medical",
        notes=CLINIC_PROPOSAL_NOTE,
        granted_by=by,
        status="pending",
    )
    _audit(
        by,
        school,
        "create",
        excuse,
        {"kind": "medical", "status": "pending", "source": "clinic_visit", "day": day.isoformat()},
    )
    return excuse


@transaction.atomic
def approve_excuse(
    excuse: AbsenceExcuse, *, by: CustomUser, reason: str, ip: str | None = None
) -> int:
    """النائبُ يقبل عذراً أُرسل إليه — بسبب — فيُكتب على صفوفه. يُعيد عددَ الحصص."""
    reason = (reason or "").strip()
    excuse = AbsenceExcuse.objects.select_for_update().get(pk=excuse.pk)
    if excuse.status != "pending":
        raise ExcuseError("هذا العذرُ ليس بانتظار النائب.")
    if not reason:
        raise ExcuseError("اكتب سببَ القبول بعد المهلة.")
    rows = StudentAttendance.objects.filter(
        student=excuse.student,
        school=excuse.school,
        status="absent",
        excuse_type="",
        session__date__gte=excuse.date_from,
        session__date__lte=excuse.date_to,
    )
    if not rows.exists():
        raise ExcuseError("لم يبقَ غيابٌ بلا عذرٍ في مدّة هذا العذر — ارفضه.")
    covered = rows.update(excuse=excuse, excuse_type=excuse.kind)
    excuse.status = "accepted"
    excuse.after_deadline = True
    excuse.override_reason = reason
    excuse.reviewed_by = by
    excuse.reviewed_at = timezone.now()
    excuse.save(
        update_fields=["status", "after_deadline", "override_reason", "reviewed_by", "reviewed_at"]
    )
    _audit(
        by,
        excuse.school,
        "update",
        excuse,
        {"decision": "accepted", "has_reason": True, "rows": covered},
        ip=ip,
    )
    return covered


@transaction.atomic
def reject_excuse(
    excuse: AbsenceExcuse, *, by: CustomUser, reason: str, ip: str | None = None
) -> None:
    """النائبُ يرفض عذراً أُرسل إليه — بسبب. يبقى السجلُّ ومستندُه، والغيابُ بلا عذر."""
    reason = (reason or "").strip()
    excuse = AbsenceExcuse.objects.select_for_update().get(pk=excuse.pk)
    if excuse.status != "pending":
        raise ExcuseError("هذا العذرُ ليس بانتظار النائب.")
    if not reason:
        raise ExcuseError("اكتب سببَ الرفض.")
    excuse.status = "rejected"
    excuse.rejection_reason = reason
    excuse.reviewed_by = by
    excuse.reviewed_at = timezone.now()
    excuse.save(update_fields=["status", "rejection_reason", "reviewed_by", "reviewed_at"])
    _audit(by, excuse.school, "update", excuse, {"decision": "rejected", "has_reason": True}, ip=ip)


@transaction.atomic
def revoke_excuse(
    excuse: AbsenceExcuse,
    *,
    by: CustomUser,
    reason: str,
    may_override: bool = False,
    ip: str | None = None,
) -> int:
    """يُلغي عذراً أُدخل خطأً (أو يسحب منتظراً) ويُعيد صفوفَه «بلا عذر». يُعيد عددَ الصفوف.

    - **المرفوضُ لا يُحذف**: قرارُ النائب ومستندُه سجلٌّ يبقى، ولا يُمحى ليُرسَل من جديد.
    - **ما قبله النائبُ لا يُلغيه إلّا من يملك القبولَ بعد المهلة.**
    - ومستندُ ما يُحذف يُحذف معه — لا يبقى بيانٌ صحّيٌّ بلا سجلٍّ يدلّ عليه.
    """
    reason = (reason or "").strip()
    if not reason:
        raise ExcuseError("اكتب سببَ الإلغاء.")
    excuse = AbsenceExcuse.objects.select_for_update().get(pk=excuse.pk)
    if excuse.status == "rejected":
        raise ExcuseError("رفضه النائبُ الإداريّ — والقرارُ سجلٌّ لا يُحذف.")
    if excuse.status == "accepted" and excuse.after_deadline and not may_override:
        raise ExcuseError("قبله النائبُ الإداريّ بعد المهلة — لا يُلغيه إلّا هو.")
    restored = excuse.rows.update(excuse=None, excuse_type="")
    _audit(
        by,
        excuse.school,
        "delete",
        excuse,
        {
            "has_reason": True,
            "status": excuse.status,
            "kind": excuse.kind,
            "from": excuse.date_from.isoformat(),
            "to": excuse.date_to.isoformat(),
            "rows": restored,
            "document": bool(excuse.document),
        },
        ip=ip,
    )
    if excuse.document:
        excuse.document.delete(save=False)
    excuse.delete()
    return restored
