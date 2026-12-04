"""كتاباتُ «متابعات الوزارة»: الحفظُ متساوي الأثر، وتحديثُ التوصية، والحذفُ الناعم.

السجلّاتُ والإشعاراتُ بالمعرّفات والرموز فقط: لا أسماءَ (ومنها الزائر) ولا نصوصَ توصياتٍ ولا
أسماءَ ملفّات (PDPPL). والصلاحيةُ تُفحص في العرض قبل الاستدعاء.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import logging
import uuid
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import Any

from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.core.files.base import File
from django.db import transaction
from django.http import HttpRequest, QueryDict
from django.urls import reverse
from django.utils import timezone

from core.academic_calendar import academic_year_for_school
from core.audit_repr import masked_repr
from core.models import AuditLog, CustomUser, School

from . import ministry_followups_selectors as selectors
from .evidence_files import screen_evidence
from .ministry_followups_catalog import BY_CODE, SUBJECT_TITLES, SUPERVISION_CODE
from .ministry_followups_models import (
    DONE,
    FOLLOW_TYPES,
    RECOMMENDATION_STATUS,
    MinistryFollowUp,
    MinistryFollowUpAttachment,
    MinistryRecommendation,
)
from .school_plans_selectors import staff_queryset

logger = logging.getLogger(__name__)

FIELDS = (
    "entity_code",
    "subject_code",
    "follow_date",
    "follow_type",
    "visitor_name",
    "visitor_title",
    "topic",
    "notes_summary",
)
LIMITS = {"visitor_name": 120, "visitor_title": 120, "topic": 200}


class MinistryError(ValueError):
    """مُدخَلٌ مرفوض — رسالتُه تُعرض للمستخدم."""


@dataclass
class RecommendationRow:
    rec_id: str
    text: str
    assignee: str
    due_date: str


@dataclass
class FormData:
    values: dict[str, str] = field(default_factory=dict)
    recommendations: list[RecommendationRow] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)


def parse_post(post: QueryDict) -> FormData:
    values = {name: post.get(name, "").strip() for name in FIELDS}
    columns = [post.getlist(n) for n in ("rec_id", "rec_text", "rec_assignee", "rec_due")]
    rows = [
        RecommendationRow(rec_id, text.strip(), assignee, due)
        for rec_id, text, assignee, due in zip(*columns, strict=False)
    ]
    # صفٌّ لم يُملأ منه شيءٌ يُهمَل.
    rows = [r for r in rows if r.text or r.assignee or r.due_date]
    return FormData(values, rows, post.getlist("removed_id"))


def stored_data(
    followup: MinistryFollowUp | None, recommendations: list[MinistryRecommendation]
) -> FormData:
    if followup is None:
        values = dict.fromkeys(FIELDS, "")
        values["follow_date"] = timezone.localdate().isoformat()
        return FormData(values, [RecommendationRow(str(uuid.uuid4()), "", "", "")])
    values = {name: str(getattr(followup, name)) for name in FIELDS}
    rows = [
        RecommendationRow(str(r.pk), r.text, str(r.assignee_id), r.due_date.isoformat())
        for r in recommendations
    ]
    return FormData(values, rows)


def _uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


def _date(value: str, message: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise MinistryError(message) from None


def _clean_values(values: dict[str, str]) -> dict[str, Any]:
    clean: dict[str, Any] = dict(values)
    code, subject = values["entity_code"], values["subject_code"]
    if code not in BY_CODE:
        raise MinistryError("اختر الجهة من القائمة.")
    if code == SUPERVISION_CODE and subject not in SUBJECT_TITLES:
        raise MinistryError("المادة إلزامية لإدارة التوجيه التربوي.")
    if code != SUPERVISION_CODE and subject:
        raise MinistryError("المادة لإدارة التوجيه التربوي وحدها.")
    clean["follow_date"] = _date(values["follow_date"], "تاريخ المتابعة غير صالح.")
    if clean["follow_date"] > timezone.localdate():
        raise MinistryError("تاريخ المتابعة لا يكون في المستقبل.")
    if values["follow_type"] not in dict(FOLLOW_TYPES):
        raise MinistryError("اختر نوع المتابعة.")
    if not values["visitor_name"] or not values["topic"]:
        raise MinistryError("اسم الزائر والموضوع إلزاميان.")
    if any(len(values[name]) > limit for name, limit in LIMITS.items()):
        raise MinistryError("أحد الحقول القصيرة أطول من المسموح.")
    return clean


def _audit(
    row: MinistryFollowUp | MinistryRecommendation | MinistryFollowUpAttachment,
    followup: MinistryFollowUp,
    action: str,
    event: str,
    request: HttpRequest,
) -> None:
    AuditLog.log(
        user=request.user,
        action=action,
        model_name="other",
        object_id=row.pk,
        object_repr=masked_repr(row),
        changes={"event": event, "entity": followup.entity_code, "followup": str(followup.pk)},
        request=request,
    )


def log_download(
    row: MinistryRecommendation | MinistryFollowUpAttachment,
    followup: MinistryFollowUp,
    request: HttpRequest,
) -> None:
    _audit(row, followup, "view", "download", request)


def _forget(*user_ids: Any) -> None:
    keys = [selectors.pending_cache_key(pk) for pk in set(user_ids) if pk]
    if keys:
        transaction.on_commit(lambda: cache.delete_many(keys))


def _send(school: School, user: CustomUser, title: str, url: str, object_id: Any) -> None:
    """عنوانٌ ورابطٌ فقط — وتعذُّرُ الإشعار لا يُسقط العملية."""
    try:
        from notifications.hub import NotificationHub

        NotificationHub.dispatch(
            event_type="observation",
            school=school,
            recipients=[user],
            title=title,
            related_url=url,
            related_object_id=str(object_id),
        )
    except Exception:  # noqa: BLE001 — الإشعار لا يُسقط العملية
        logger.error("ministry_followup_notify_failed id=%s", object_id)


def _notify_assignee(school: School, rec: MinistryRecommendation, user: CustomUser) -> None:
    url = reverse("ministry_recommendations_mine")
    # معرّفُ التوصية لا المتابعة: توصيتان لمسؤولٍ واحدٍ إشعاران.
    transaction.on_commit(lambda: _send(school, user, "أُسندت إليك توصية وزارية", url, rec.pk))


def _assignee(school: School, value: str, current: Any) -> CustomUser:
    wanted = _uuid(value)
    if wanted is None:
        raise MinistryError("اختر مسؤولًا لكل توصية.")
    if wanted == current:
        return CustomUser.objects.get(pk=wanted)
    user = staff_queryset(school).filter(pk=wanted).first()
    if user is None:
        raise MinistryError("اختر موظفًا نشطًا من المدرسة.")
    return user


def _save_recommendation(
    followup: MinistryFollowUp,
    row: RecommendationRow,
    existing: dict[uuid.UUID, MinistryRecommendation],
    request: HttpRequest,
) -> None:
    if not row.text:
        raise MinistryError("نص التوصية إلزامي.")
    due = _date(row.due_date, "موعد التوصية إلزامي.")
    # بلا معرّفٍ من المتصفّح: يُشتقّ من المحتوى فلا تتكرّر التوصيةُ بإعادة الإرسال.
    pk = _uuid(row.rec_id) or uuid.uuid5(followup.pk, f"{row.text}|{row.assignee}|{due}")
    rec = existing.get(pk)
    if rec is None:
        if MinistryRecommendation.all_objects.filter(pk=pk).exists():
            return  # حُذفت سابقًا أو تخصّ متابعةً أخرى: لا تُنشأ ولا تُمسّ.
        assignee = _assignee(followup.school, row.assignee, None)
        rec = MinistryRecommendation.objects.create(
            pk=pk,
            school=followup.school,
            followup=followup,
            text=row.text,
            assignee=assignee,
            due_date=due,
        )
        previous = None
    else:
        assignee = _assignee(followup.school, row.assignee, rec.assignee_id)
        previous = rec.assignee_id
        if (rec.text, previous, rec.due_date) == (row.text, assignee.pk, due):
            return
        rec.text, rec.assignee, rec.due_date = row.text, assignee, due
        rec.save(update_fields=["text", "assignee", "due_date", "updated_by", "updated_at"])
        _audit(rec, followup, "update", "recommendation_update", request)
    if previous != assignee.pk:
        _forget(previous, assignee.pk)
        _audit(rec, followup, "update", "assign", request)
        _notify_assignee(followup.school, rec, assignee)


def _save_recommendations(followup: MinistryFollowUp, data: FormData, request: HttpRequest) -> None:
    existing = {
        r.pk: r
        for r in MinistryRecommendation.objects.select_for_update().filter(followup=followup)
    }
    # الحذفُ صريحٌ بزرّ الصفّ وحدَه: نموذجٌ قديمٌ لا يُسقط توصيةً أضافها غيرُه.
    removed = {_uuid(value) for value in data.removed}
    for pk, rec in existing.items():
        if pk in removed:
            rec.delete()
            _forget(rec.assignee_id)
            _audit(rec, followup, "delete", "recommendation_delete", request)
    for row in data.recommendations:
        if _uuid(row.rec_id) not in removed:
            _save_recommendation(followup, row, existing, request)


def _save_attachments(
    followup: MinistryFollowUp, uploads: list[tuple[uuid.UUID, File]], request: HttpRequest
) -> None:
    for pk, clean in uploads:
        if MinistryFollowUpAttachment.all_objects.filter(pk=pk).exists():
            continue
        row = MinistryFollowUpAttachment.objects.create(
            pk=pk,
            school=followup.school,
            followup=followup,
            file=clean,
            uploader=request.user,  # type: ignore[misc]
        )
        _audit(row, followup, "create", "attachment", request)


def _screened(upload: File) -> File:
    clean = screen_evidence(upload)
    # اسمُ الملف قد يحمل اسمَ شخص: يُحفظ باسمٍ عشوائيٍّ بامتداده.
    clean.name = f"{uuid.uuid4().hex}{PurePath(clean.name or '').suffix.lower()}"
    return clean


def _prepare(followup_pk: uuid.UUID, uploads: list[File]) -> list[tuple[uuid.UUID, File]]:
    """يفحص كلَّ الملفّات قبل أيّ كتابة، ومعرّفُ كلٍّ من محتواه الأصليّ فلا يتكرّر بإعادة الإرسال."""
    prepared = []
    for upload in uploads:
        digest = hashlib.sha256()
        for chunk in upload.chunks():
            digest.update(chunk)
        upload.seek(0)
        prepared.append((uuid.uuid5(followup_pk, digest.hexdigest()), _screened(upload)))
    return prepared


@transaction.atomic
def save_followup(
    school: School,
    pk: uuid.UUID,
    data: FormData,
    uploads: list[File],
    request: HttpRequest,
) -> MinistryFollowUp:
    """ينشئ المتابعةَ بهذا المعرّف أو يحدّثها؛ وإعادةُ الإرسال بلا أثرٍ ثانٍ.

    القسمُ يُفحص للجهة المطلوبة وللجهة المحفوظة معًا.
    """
    user: CustomUser = request.user  # type: ignore[assignment]
    # قفلٌ لا يعطّل المفاتيحَ الأجنبيّة للمدرسة، يرتّب إرسالين متزامنين لمتابعةٍ لم تُنشأ بعد.
    School.objects.select_for_update(no_key=True).filter(pk=school.pk).first()
    followup = selectors.find_followup(school, pk)
    if followup is not None and not selectors.can_manage_entity(user, followup.entity_code):
        raise PermissionDenied
    clean = _clean_values(data.values)
    if not selectors.can_manage_entity(user, clean["entity_code"]):
        raise PermissionDenied
    prepared = _prepare(pk, uploads)
    year = academic_year_for_school(school, on=clean["follow_date"])
    if followup is None:
        followup = MinistryFollowUp.objects.create(
            pk=pk, school=school, academic_year=year, recorder=user, **clean
        )
        _audit(followup, followup, "create", "create", request)
    else:
        changed = [name for name in FIELDS if getattr(followup, name) != clean[name]]
        if changed:
            for name in changed:
                setattr(followup, name, clean[name])
            followup.academic_year = year
            followup.save(update_fields=[*changed, "academic_year", "updated_by", "updated_at"])
            _audit(followup, followup, "update", "update", request)
    _save_recommendations(followup, data, request)
    _save_attachments(followup, prepared, request)
    return followup


@transaction.atomic
def update_recommendation(
    rec: MinistryRecommendation,
    status: str,
    note: str,
    evidence: File | None,
    request: HttpRequest,
) -> None:
    """الحالةُ وملاحظةُ التنفيذ والدليلُ وحدَها — للمسؤول أو لمدير المتابعة."""
    if status not in dict(RECOMMENDATION_STATUS):
        raise MinistryError("اختر الحالة من القائمة.")
    clean = _screened(evidence) if evidence is not None else None
    user: CustomUser = request.user  # type: ignore[assignment]
    locked = MinistryRecommendation.objects.select_for_update().get(pk=rec.pk, school=rec.school_id)
    previous = locked.status
    locked.status = status
    locked.execution_note = note.strip()
    fields = ["status", "execution_note", "updated_by", "updated_at"]
    if clean is not None:
        locked.evidence = clean  # type: ignore[assignment]
        fields.append("evidence")
    if status != previous:
        done = status == DONE
        locked.closed_at = timezone.now() if done else None
        locked.closed_by = user if done else None
        fields += ["closed_at", "closed_by"]
    locked.save(update_fields=fields)
    followup = rec.followup
    event = "status" if status != previous else "execution"
    _audit(locked, followup, "update", event, request)
    if status == previous:
        return
    _forget(locked.assignee_id)
    recorder = followup.recorder
    if status == DONE and recorder is not None:
        url = reverse("ministry_followup_detail", args=[followup.pk])
        transaction.on_commit(
            lambda: _send(rec.school, recorder, "نُفّذت توصية وزارية", url, followup.pk)
        )


@transaction.atomic
def delete_followup(followup: MinistryFollowUp, request: HttpRequest) -> None:
    """حذفٌ ناعم؛ وتوصياتُها تختفي من «توصياتي» بتصفية المتابعة المحذوفة."""
    assignees = MinistryRecommendation.objects.filter(followup=followup).values_list(
        "assignee_id", flat=True
    )
    _forget(*assignees)
    followup.delete()
    _audit(followup, followup, "delete", "delete", request)
