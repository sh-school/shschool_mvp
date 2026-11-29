"""القراءةُ في «تقارير أولياء الأمور» (W-20261129-001)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, NamedTuple

from django.db.models import Count, Q, QuerySet
from django.shortcuts import get_object_or_404

from core.models import ClassGroup, CustomUser, ParentStudentLink, School, StudentEnrollment
from core.models.crypto import hmac_field

from .models import ParentReportBatch, ParentReportLink

#: الصفوفُ من السابع إلى الثاني عشر.
GRADES: tuple[str, ...] = ("G7", "G8", "G9", "G10", "G11", "G12")


class LinkRow(NamedTuple):
    link: ParentReportLink
    group: ClassGroup | None


def enrolled_students_by_national_id(
    school: School, national_ids: Iterable[str]
) -> dict[str, CustomUser]:
    """{الرقم الشخصيّ: الطالب} للمقيَّدين قيداً نشطاً في المدرسة — البحثُ بالبصمة."""
    by_hmac = {hmac_field(nid): nid for nid in national_ids if nid.isdigit()}
    rows = StudentEnrollment.objects.filter(
        is_active=True,
        class_group__school=school,
        class_group__grade__in=GRADES,
        student__national_id_hmac__in=list(by_hmac),
    ).select_related("student")
    return {by_hmac[row.student.national_id_hmac]: row.student for row in rows}


def current_classes(school: School, student_ids: Iterable[Any]) -> dict[Any, Any]:
    """{الطالب: شعبتُه} — أحدثُ قيدٍ نشط."""
    rows = (
        StudentEnrollment.objects.filter(
            is_active=True, class_group__school=school, student_id__in=list(student_ids)
        )
        .select_related("class_group")
        .newest_first()
    )
    classes: dict[Any, Any] = {}
    for row in rows:
        classes.setdefault(row.student_id, row.class_group)
    return classes


def parent_phones_by_student(school: School, student_ids: Iterable[Any]) -> dict[Any, list[str]]:
    """{الطالب: هواتفُ أوليائه} بلا تكرار، ومن لا هاتفَ لوليّه غائبٌ عن القاموس."""
    rows = (
        ParentStudentLink.objects.filter(school=school, student_id__in=list(student_ids))
        .select_related("parent")
        .order_by("-is_primary", "created_at")
    )
    phones: dict[Any, list[str]] = {}
    for row in rows:
        phone = row.parent.get_phone_decrypted().strip()
        if phone and phone not in phones.get(row.student_id, []):
            phones.setdefault(row.student_id, []).append(phone)
    return phones


def batches_with_counts(school: School) -> QuerySet[ParentReportBatch]:
    return (
        ParentReportBatch.objects.filter(school=school)
        .annotate(
            link_total=Count("links"),
            opened_total=Count("links", filter=Q(links__open_count__gt=0)),
        )
        .order_by("-created_at")
    )


def batch_or_404(school: School, batch_id: Any) -> ParentReportBatch:
    return get_object_or_404(ParentReportBatch, pk=batch_id, school=school)


def link_or_404(school: School, link_id: Any) -> ParentReportLink:
    return get_object_or_404(ParentReportLink, pk=link_id, school=school)


def batch_links(batch: ParentReportBatch) -> list[LinkRow]:
    """روابطُ الدفعة بالاسم وشعبةُ كلٍّ (استعلامان لا استعلامٌ لكلّ صفّ)."""
    links = list(batch.links.select_related("student").order_by("student__full_name"))
    classes = current_classes(batch.school, [link.student_id for link in links])
    return [LinkRow(link, classes.get(link.student_id)) for link in links]
