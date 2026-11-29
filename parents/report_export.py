"""ملفُّ Excel لروابط دفعةٍ (W-20261129-001) — يُولَّد عند الطلب ولا يُخزَّن.

ورقةٌ لكلّ صفٍّ من السابع إلى الثاني عشر بسطرٍ لكلّ وليّ أمرٍ له هاتف، وورقةُ «بلا هاتف».
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from django.utils import timezone

from core.excel_safety import safe_append
from core.export_utils import apply_print_footer, autofit_columns, excel_table_styles

from .models import ParentReportBatch
from .report_selectors import GRADES, batch_links, parent_phones_by_student

HEADERS = ["اسم الطالب", "الشعبة", "هاتف ولي الأمر", "الرابط", "نص الرسالة"]
NO_PHONE_SHEET = "بلا هاتف"


ARABIC_MONTHS = (
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
)
#: شهرُ الدفعات المرفوعة قبل حفظ الشهر مع الدفعة.
LEGACY_MONTH = date(2026, 11, 1)


def month_label(month: date) -> str:
    return f"{ARABIC_MONTHS[month.month - 1]} {month.year}"


def message_text(student_name: str, url: str, school_name: str, month: date) -> str:
    # سطرُ المدرسة من سجلّها لا مثبَّتاً: المنصّةُ متعدّدةُ المدارس.
    return (
        f"ولي أمر الطالب {student_name} المحترم، تقرير أداء ابنكم لشهر {month_label(month)}: {url}\n"
        f"{school_name}"
    )


def _new_sheet(workbook: Any, title: str) -> Any:
    sheet = workbook.create_sheet(title)
    sheet.sheet_view.rightToLeft = True
    sheet.freeze_panes = "A2"
    safe_append(sheet, HEADERS)
    return sheet


def _style(sheet: Any) -> None:
    styles = excel_table_styles()
    for row in sheet.iter_rows():
        for cell in row:
            header = cell.row == 1
            cell.font = styles.header_font if header else styles.cell_font
            cell.alignment = styles.header_align if header else styles.data_align
            cell.border = styles.border
            if header:
                cell.fill = styles.header_fill
    autofit_columns(sheet, 1)


def build_links_workbook(
    batch: ParentReportBatch, url_for: Callable[[str], str]
) -> tuple[Any, int]:
    """(المصنَّف، عددُ السطور) — الروابطُ السارية وحدَها: الملغاةُ والمنتهيةُ لا تُرسَل."""
    from openpyxl import Workbook

    workbook = Workbook()
    workbook.remove(workbook.active)
    sheets = {grade: _new_sheet(workbook, f"الصف {grade.removeprefix('G')}") for grade in GRADES}
    no_phone = _new_sheet(workbook, NO_PHONE_SHEET)

    now = timezone.now()
    live = [
        row
        for row in batch_links(batch)
        if batch.revoked_at is None and row.link.revoked_at is None and row.link.expires_at > now
    ]
    phones = parent_phones_by_student(batch.school, [row.link.student_id for row in live])
    live.sort(
        key=lambda row: (row.group.school_order if row.group else 0, row.link.student.full_name)
    )
    rows = 0
    for link, group in live:
        # من لم يعد مقيَّداً بعد الرفع لا يُراسَل وليُّه.
        if group is None or group.grade not in sheets:
            continue
        url = url_for(link.token)
        name = link.student.full_name
        message = message_text(name, url, batch.school.name, batch.report_month or LEGACY_MONTH)
        numbers = phones.get(link.student_id, [])
        for phone in numbers:
            # الهاتفُ بلا «+»: بادئتُه رمزُ صيغةٍ يحيّده الكاتبُ المركزيّ بفاصلةٍ تفسد الرقم.
            safe_append(
                sheets[group.grade],
                [name, group.short_label, phone.removeprefix("+"), url, message],
            )
        if not numbers:
            safe_append(no_phone, [name, group.short_label, "", url, message])
        rows += len(numbers) or 1

    for sheet in workbook.worksheets:
        _style(sheet)
    apply_print_footer(workbook, batch.school)
    return workbook, rows
