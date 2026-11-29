"""الكتابةُ في «تقارير أولياء الأمور»: رفعُ الدفعة، وفتحُ الرابط، والإلغاء (W-20261129-001/002).

لا يُكتب في السجلّات رقمٌ شخصيّ ولا هاتف ولا اسمُ ملفٍّ من الـZIP (اسمُه الرقمُ الشخصيّ).
"""

from __future__ import annotations

import hashlib
import secrets
import zipfile
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import PurePosixPath
from typing import IO, Any

from django.core.files.base import ContentFile
from django.db.models import F
from django.utils import timezone

from core.models import CustomUser, School

from .models import ParentReportBatch, ParentReportLink
from .report_selectors import enrolled_students_by_national_id, parent_phones_by_student

LINK_LIFETIME = timedelta(days=30)
MAX_FILES = 3000
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 600 * 1024 * 1024

#: أرقامٌ عربيّةٌ وفارسيّةٌ قد يكتبها هاتفُ وليّ الأمر.
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


class UploadError(Exception):
    """ملفُّ ZIP لا يُقبل — نصُّه يُعرض للمطوّر."""


@dataclass
class UploadSummary:
    batch: ParentReportBatch
    matched: int = 0
    unmatched: int = 0
    without_phone: int = 0
    created: int = 0


def _pdf_entries(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    entries = []
    for info in archive.infolist():
        path = PurePosixPath(info.filename)
        # مخلّفاتُ ضغط macOS ليست تقارير.
        if info.is_dir() or "__MACOSX" in path.parts or path.name.startswith("."):
            continue
        entries.append(info)
    if not entries:
        raise UploadError("الملف المضغوط لا يحوي ملفّات.")
    if len(entries) > MAX_FILES:
        raise UploadError(f"الملف المضغوط يحوي أكثر من {MAX_FILES} ملف.")
    if sum(info.file_size for info in entries) > MAX_TOTAL_BYTES:
        raise UploadError("حجمُ الملفّات بعد فكّ الضغط أكبرُ من المسموح.")
    return entries


def _read_pdf(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes | None:
    """محتوى المدخل إن كان PDF بحجمٍ مقبول — والقراءةُ محدودةٌ فلا يخدعنا حجمٌ مُعلَن."""
    if not info.filename.lower().endswith(".pdf"):
        return None
    try:
        with archive.open(info) as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
    except (RuntimeError, NotImplementedError, zipfile.BadZipFile) as exc:
        raise UploadError("تعذّرت قراءةُ الملف المضغوط (مشفَّرٌ أو تالف).") from exc
    if len(data) > MAX_FILE_BYTES or not data.startswith(b"%PDF"):
        return None
    return data


def store_report(
    batch: ParentReportBatch, student: CustomUser, data: bytes, link: ParentReportLink | None
) -> bool:
    """ينشئ رابطَ الطالب أو يحدّث ملفَّه — ويرجع `True` إن أُنشئ.

    الرمزُ والصلاحيّةُ والإلغاءُ والقفلُ تبقى عند إعادة الرفع؛ والملفُّ غيرُ المتغيّر لا يُكتب ثانيةً،
    فرفعٌ انقطع يُستأنف بإعادته.
    """
    digest = hashlib.sha256(data).hexdigest()
    if link is not None and link.file_sha256 == digest:
        return False
    created = link is None
    old_name = ""
    if link is None:
        link = ParentReportLink(
            school=batch.school,
            batch=batch,
            student=student,
            token=secrets.token_urlsafe(24),
            expires_at=timezone.now() + LINK_LIFETIME,
        )
    else:
        old_name = link.file.name or ""
    link.file_sha256 = digest
    link.file.save("report.pdf", ContentFile(data), save=False)
    link.save()
    if old_name:
        link.file.storage.delete(old_name)
    return created


def upload_batch(
    school: School,
    title: str,
    upload: IO[bytes],
    user: Any,
    report_month: date | None = None,
) -> UploadSummary:
    """يطابق كلَّ ملفٍّ بطالبٍ مسجَّلٍ في المدرسة باسمه (الرقم الشخصيّ) ويحفظه في التخزين الخاصّ."""
    title = " ".join(title.split())[:120]
    if not title:
        raise UploadError("اكتب عنوان الدفعة.")
    try:
        archive = zipfile.ZipFile(upload)
    except zipfile.BadZipFile as exc:
        raise UploadError("الملفّ المرفوع ليس ملفَّ ZIP صالحاً.") from exc

    with archive:
        entries = _pdf_entries(archive)
        stems = {
            info.filename: PurePosixPath(info.filename).stem.strip().translate(_DIGITS)
            for info in entries
        }
        students = enrolled_students_by_national_id(school, set(stems.values()))
        batch, _ = ParentReportBatch.objects.get_or_create(
            school=school,
            title=title,
            defaults={
                "created_by": user,
                "report_month": report_month or timezone.localdate().replace(day=1),
            },
        )
        if batch.revoked_at:
            raise UploadError("هذه الدفعةُ ملغاة — ارفع بعنوانٍ جديد.")
        existing = {link.student_id: link for link in batch.links.all()}
        summary = UploadSummary(batch=batch)
        matched: set[Any] = set()
        for info in entries:
            student = students.get(stems[info.filename])
            data = _read_pdf(archive, info) if student is not None else None
            if student is None or data is None or student.pk in matched:
                summary.unmatched += 1
                continue
            matched.add(student.pk)
            summary.created += store_report(batch, student, data, existing.get(student.pk))

    summary.matched = len(matched)
    phones = parent_phones_by_student(school, matched)
    summary.without_phone = sum(1 for student_id in matched if not phones.get(student_id))
    return summary


def parse_month(raw: str) -> date | None:
    """«YYYY-MM» إلى أوّل الشهر، أو لا شيءَ إن لم يُقرأ."""
    try:
        year, month = raw.split("-")
        return date(int(year), int(month), 1)
    except ValueError:
        return None


def find_open_link(token: str) -> ParentReportLink | None:
    """الرابطُ الصالحُ وحدَه: موجودٌ ولم يُلغَ هو ولا دفعتُه ولم ينتهِ."""
    return ParentReportLink.objects.filter(
        token=token,
        revoked_at__isnull=True,
        batch__revoked_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).first()


def record_open(link: ParentReportLink) -> None:
    """يسجّل وقتَ الفتح؛ الزيادةُ بتعبيرٍ في قاعدة البيانات فلا يضيع عدٌّ مع فتحاتٍ متزامنة."""
    now = timezone.now()
    ParentReportLink.objects.filter(pk=link.pk, first_opened_at__isnull=True).update(
        first_opened_at=now
    )
    ParentReportLink.objects.filter(pk=link.pk).update(
        last_opened_at=now, open_count=F("open_count") + 1
    )


def revoke_batch(batch: ParentReportBatch) -> None:
    if batch.revoked_at is None:
        batch.revoked_at = timezone.now()
        batch.save(update_fields=["revoked_at"])


def revoke_link(link: ParentReportLink) -> None:
    if link.revoked_at is None:
        link.revoked_at = timezone.now()
        link.save(update_fields=["revoked_at"])
