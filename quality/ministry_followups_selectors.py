"""قراءاتُ «متابعات الوزارة» وصلاحياتُها — كلُّ استعلامٍ مقيّدٌ بالمدرسة.

القسمُ يُشتقّ من قدرتَي المتابعة القائمتين فوق بوّابة `quality.ministry_followups_manage`:
المديرُ يحملهما، ولكلّ نائبٍ قدرةُ قسمه وحدَه.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable
from typing import Any

from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db.models import BooleanField, Count, ExpressionWrapper, Q, QuerySet
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone

from core.academic_calendar import academic_year_for_school
from core.capabilities import has_capability
from core.models import CustomUser, School

from .ministry_followups_catalog import BY_CODE, ENTITIES, SUBJECTS, SUPERVISION_CODE, Entity
from .ministry_followups_models import (
    DONE,
    MinistryFollowUp,
    MinistryFollowUpAttachment,
    MinistryRecommendation,
)
from .school_plans_selectors import SECTION_CAPABILITY, staff_queryset

MANAGE = "quality.ministry_followups_manage"
CACHE_SECONDS = 600
STATE_FILTERS = [("overdue", "فيها متأخر"), ("open", "فيها مفتوح"), ("closed", "مغلقة كلها")]


def managed_sections(user: CustomUser) -> tuple[str, ...]:
    if not has_capability(user, MANAGE):
        return ()
    return tuple(s for s, cap in SECTION_CAPABILITY.items() if has_capability(user, cap))


def managed_entities(user: CustomUser) -> tuple[Entity, ...]:
    sections = managed_sections(user)
    return tuple(e for e in ENTITIES if e.section in sections)


def can_manage_entity(user: CustomUser, code: str) -> bool:
    entity = BY_CODE.get(code)
    return entity is not None and entity.section in managed_sections(user)


def find_followup(school: School, pk: uuid.UUID) -> MinistryFollowUp | None:
    """الصفُّ القائمُ بهذا المعرّف أو None؛ ومعرّفُ مدرسةٍ أخرى أو محذوفٍ 404 (لا يُعاد استعمالُه)."""
    row = MinistryFollowUp.all_objects.filter(pk=pk).first()
    if row is None:
        return None
    if row.school_id != school.pk or row.is_deleted:
        raise Http404
    return row


def managed_followup(school: School, user: CustomUser, pk: uuid.UUID) -> MinistryFollowUp:
    """المتابعةُ لمدير قسمها وإلا 403؛ ومتابعةُ مدرسةٍ أخرى 404."""
    followup = get_object_or_404(
        MinistryFollowUp.objects.select_related("recorder"), pk=pk, school=school
    )
    if not can_manage_entity(user, followup.entity_code):
        raise PermissionDenied
    return followup


def _has_evidence() -> ExpressionWrapper:
    """أللتوصية دليلٌ؟ — بلا قراءةِ الملفّ نفسِه."""
    return ExpressionWrapper(~Q(evidence=""), output_field=BooleanField())


def recommendations_of(followup: MinistryFollowUp) -> list[MinistryRecommendation]:
    return list(
        MinistryRecommendation.objects.filter(followup=followup, school=followup.school_id)
        .select_related("assignee", "closed_by")
        .defer("evidence")
        .annotate(has_evidence=_has_evidence())
        .order_by("due_date", "created_at")
    )


def attachments_of(followup: MinistryFollowUp) -> QuerySet[MinistryFollowUpAttachment]:
    return (
        MinistryFollowUpAttachment.objects.filter(followup=followup, school=followup.school_id)
        .defer("file")
        .order_by("uploaded_at", "pk")
    )


def attachment_for_download(
    followup: MinistryFollowUp, file_pk: uuid.UUID
) -> MinistryFollowUpAttachment:
    return get_object_or_404(
        MinistryFollowUpAttachment, pk=file_pk, followup=followup, school=followup.school_id
    )


def recommendation_for_user(
    school: School, user: CustomUser, pk: uuid.UUID
) -> tuple[MinistryRecommendation, bool]:
    """التوصيةُ لمسؤولها أو لمدير قسمها وإلا 403. يعيد معها: أهو مديرُ المتابعة؟"""
    row = get_object_or_404(
        MinistryRecommendation.objects.select_related("followup", "followup__recorder", "assignee"),
        pk=pk,
        school=school,
        followup__is_deleted=False,
    )
    manage = can_manage_entity(user, row.followup.entity_code)
    if not manage and row.assignee_id != user.pk:
        raise PermissionDenied
    return row, manage


def staff_choices(school: School, keep: Iterable[str] = ()) -> list[tuple[str, str]]:
    """موظّفو المدرسة النشطون، ومعهم مسؤولو توصيات هذه المدرسة ولو عُطِّلوا (فلا يضيع اختيارُهم)."""
    ids = []
    for value in keep:
        try:
            ids.append(uuid.UUID(value))
        except ValueError:
            continue
    active = staff_queryset(school).values_list("pk", flat=True)
    # المعرّفُ الآتي من النموذج لا يكشف اسمَ من ليس مسؤولَ توصيةٍ في المدرسة.
    kept = MinistryRecommendation.objects.filter(school=school, assignee__in=ids).values_list(
        "assignee", flat=True
    )
    people = CustomUser.objects.filter(Q(pk__in=active) | Q(pk__in=kept)).order_by("full_name")
    return [(str(pk), name) for pk, name in people.values_list("pk", "full_name")]


def year_choices(school: School, current: str) -> list[str]:
    stored = MinistryFollowUp.objects.filter(school=school).values_list("academic_year", flat=True)
    return sorted({current, *stored.distinct()}, reverse=True)


def _counted(school: School, year: str, codes: list[str], today: dt.date) -> list[MinistryFollowUp]:
    """متابعاتُ العام بأعداد توصياتها في استعلامٍ واحد."""
    live = Q(recommendations__is_deleted=False)
    pending = live & ~Q(recommendations__status=DONE)
    return list(
        MinistryFollowUp.objects.filter(school=school, academic_year=year, entity_code__in=codes)
        .annotate(
            total=Count("recommendations", filter=live),
            open_count=Count("recommendations", filter=pending),
            overdue_count=Count(
                "recommendations", filter=pending & Q(recommendations__due_date__lt=today)
            ),
        )
        .order_by("-follow_date", "-created_at")
    )


def _figures(rows: list[Any]) -> dict[str, Any]:
    return {
        "followups": len(rows),
        "last_date": max((r.follow_date for r in rows), default=None),
        "open": sum(r.open_count for r in rows),
        "overdue": sum(r.overdue_count for r in rows),
    }


def _matches(row: Any, state: str) -> bool:
    if state == "overdue":
        return bool(row.overdue_count)
    if state == "open":
        return bool(row.open_count)
    if state == "closed":
        return bool(row.total) and not row.open_count
    return True


def board_context(
    school: School, user: CustomUser, params: dict[str, str], current: str
) -> dict[str, Any]:
    years = year_choices(school, current)
    year = params.get("year", "")
    if year not in years:
        year = current
    entities = managed_entities(user)
    rows = _counted(school, year, [e.code for e in entities], timezone.localdate())
    cards = []
    for entity in entities:
        own = [r for r in rows if r.entity_code == entity.code]
        subjects = []
        if entity.code == SUPERVISION_CODE:
            subjects = [
                {"title": title, **_figures([r for r in own if r.subject_code == code])}
                for code, title in SUBJECTS
            ]
        cards.append({"entity": entity, "subjects": subjects, **_figures(own)})
    entity_filter = params.get("entity", "")
    subject_filter = params.get("subject", "")
    state = params.get("state", "")
    listed = [
        r
        for r in rows
        if (not entity_filter or r.entity_code == entity_filter)
        and (not subject_filter or r.subject_code == subject_filter)
        and _matches(r, state)
    ]
    return {
        "year": year,
        "years": years,
        "cards": cards,
        "rows": listed,
        "totals": _figures(rows),
        "entities": entities,
        "subjects": SUBJECTS,
        "states": STATE_FILTERS,
        "entity_filter": entity_filter,
        "subject_filter": subject_filter,
        "state_filter": state,
    }


def mine(school: School, user: CustomUser) -> list[MinistryRecommendation]:
    """توصياتُ المستخدم وحدَه: ما يخصّها من المتابعة (الجهة والمادة والتاريخ) لا غير."""
    return list(
        MinistryRecommendation.objects.filter(
            school=school, assignee=user, followup__is_deleted=False
        )
        .select_related("followup")
        .defer("evidence")
        .annotate(has_evidence=_has_evidence())
        .order_by("due_date", "created_at")
    )


def pending_cache_key(user_id: Any) -> str:
    return f"ministry_followups:pending:{user_id}"


def has_pending_recommendations(user: CustomUser) -> bool:
    """أله توصيةٌ غيرُ منفّذة؟ — مخزّنٌ عشرَ دقائق ويُبطَل عند الإسناد وتغيير الحالة."""
    key = pending_cache_key(user.pk)
    found = cache.get(key)
    if found is None:
        school = user.get_school()
        found = bool(school) and (
            MinistryRecommendation.objects.filter(
                school=school, assignee=user, followup__is_deleted=False
            )
            .exclude(status=DONE)
            .exists()
        )
        cache.set(key, found, CACHE_SECONDS)
    return bool(found)


def current_year(school: School) -> str:
    return academic_year_for_school(school)
