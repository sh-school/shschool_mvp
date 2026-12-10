"""استيرادُ إجراءات الخطة من Excel وقالبُه (W-20261210-001).

كلُّه أو لا شيء: تُجمع الأخطاءُ كلُّها قبل أيّ كتابة. الملفُّ يُحلَّل في الذاكرة ولا يُخزَّن، والكتابةُ
متساويةُ الأثر ومفتاحُها رقمُ الإجراء داخل الخطة. السجلّاتُ بالأعداد والمعرّفات فقط (PDPPL):
لا نصَّ صفٍّ ولا منفّذًا ولا اسمَ ملفّ ولا نصَّ خطأ.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone

from core.audit_repr import masked_repr
from core.excel_safety import safe_cell
from core.models import AuditLog, CustomUser
from core.sorting import normalise_arabic

from .models.operational import ExecutorMapping
from .school_plan_actions_models import SchoolPlanAction, SchoolPlanActionMonth
from .school_plan_timing import MONTH_NAMES, PHRASES, TimingError, months_for
from .school_plans_catalog import is_content_pilot
from .school_plans_models import SchoolPlan
from .school_plans_services import _forget_owner

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ROWS = 500
HEADER_SCAN_ROWS = 10
SHOWN_ERRORS = 50
TEMPLATE_NAME = "قالب إجراءات الخطة.xlsx"

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
#: علاماتُ اتجاهٍ خفيّةٌ تأتي من النسخ واللصق.
_MARKS = re.compile("[‎‏‪-‮⁦-⁩﻿]")

#: (المفتاح، اسمُ العمود، إلزامي، الحدّ الأقصى للطول أو 0 لنصٍّ طويل).
COLUMNS: tuple[tuple[str, str, bool, int], ...] = (
    ("goal_seq", "م", False, 10),
    ("goal_text", "الهدف", True, 0),
    ("number", "رقم الإجراء", True, 20),
    ("text", "الإجراء", True, 0),
    ("executor_text", "المنفذ", True, 200),
    ("timing_text", "توقيت التنفيذ", True, 200),
    ("indicator_text", "مؤشر التنفيذ", False, 0),
)
_LONG = {"goal_text", "text", "indicator_text"}
_FIELDS = tuple(key for key, *_rest in COLUMNS)
_READ_FAIL = "تعذّرت قراءة الملف: ارفع قالب xlsx سليمًا"


class ActionsImportError(ValueError):
    """ملفٌ مرفوضٌ كلُّه — `errors` قائمةٌ بصيغة «السطر N: العمود: السبب»."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__(errors[0] if errors else "")
        self.errors = errors


@dataclass(frozen=True)
class ImportResult:
    created: int
    updated: int
    restored: int
    removed: int


def _key(text: str) -> str:
    """التطبيعُ للمطابقة: تسويةُ الحروف وضمُّ المسافات وأرقامٌ غربيّة."""
    return " ".join(normalise_arabic(text.translate(_ARABIC_DIGITS)).split())


def _clean(cell: Any, *, multiline: bool = False) -> str:
    """الخليّةُ نصًّا نظيفًا: أرقامٌ غربيّة، بلا علاماتِ اتجاه، وعددٌ صحيحٌ لا «1.0»."""
    if cell is None:
        return ""
    if isinstance(cell, float) and cell.is_integer():
        cell = int(cell)
    text = _MARKS.sub("", str(cell)).translate(_ARABIC_DIGITS).strip()
    if multiline:
        return re.sub(r"[ \t]+", " ", text)
    return " ".join(text.split())


def _read_rows(uploaded_file: Any) -> list[list[Any]]:
    name = str(getattr(uploaded_file, "name", "")).lower()
    if not name.endswith(".xlsx"):
        raise ActionsImportError(["الملف يجب أن يكون بامتداد xlsx"])
    if getattr(uploaded_file, "size", 0) > MAX_FILE_BYTES:
        raise ActionsImportError(["الملف أكبر من الحدّ المسموح (2 ميغابايت)"])
    content = uploaded_file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise ActionsImportError(["الملف أكبر من الحدّ المسموح (2 ميغابايت)"])
    if content[:2] != b"PK":
        raise ActionsImportError([_READ_FAIL])
    try:
        import openpyxl

        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        rows: list[list[Any]] = []
        for raw in wb.worksheets[0].iter_rows(values_only=True):
            rows.append(list(raw))
            if len(rows) > MAX_ROWS + HEADER_SCAN_ROWS + 1000:
                break
    except Exception:  # noqa: BLE001 — لا نُسرّب رسالة المكتبة: قد تقتبس خليّةً من الملف
        raise ActionsImportError([_READ_FAIL]) from None
    return rows


def _header(rows: list[list[Any]]) -> tuple[int, dict[str, int]]:
    """(فهرسُ صفّ العناوين، المفتاحُ ← فهرسُ العمود) من الصفوف العشرة الأولى."""
    wanted = {_key(name): key for key, name, *_r in COLUMNS}
    for index, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        found: dict[str, int] = {}
        for col, cell in enumerate(row):
            key = wanted.get(_key(_clean(cell)))
            if key and key not in found:
                found[key] = col
        if len(found) >= 2:
            return index, found
    raise ActionsImportError(["لم يوجد صف العناوين في الصفوف العشرة الأولى"])


@dataclass
class _Row:
    line: int
    values: dict[str, str]
    months: list[date]


def _check_row(line: int, values: dict[str, str], year: str) -> tuple[list[str], list[date]]:
    errors: list[str] = []
    months: list[date] = []
    for key, name, required, limit in COLUMNS:
        value = values[key]
        if required and not value:
            errors.append(f"السطر {line}: {name}: مطلوب")
        elif limit and len(value) > limit:
            errors.append(f"السطر {line}: {name}: أطول من {limit} حرفًا")
    if values["timing_text"]:
        try:
            months = months_for(values["timing_text"], year)
        except TimingError as exc:
            errors.append(f"السطر {line}: توقيت التنفيذ: {exc}")
    return errors, months


def parse_rows(uploaded_file: Any, academic_year: str) -> list[_Row]:
    """صفوفُ الملف صالحةً أو `ActionsImportError` بكلّ الأخطاء."""
    rows = _read_rows(uploaded_file)
    head, cols = _header(rows)
    missing = [name for key, name, req, _l in COLUMNS if req and key not in cols]
    if missing:
        raise ActionsImportError([f"عمود إلزامي غائب: {'، '.join(missing)}"])
    errors: list[str] = []
    parsed: list[_Row] = []
    carry = {"goal_seq": "", "goal_text": ""}
    for offset, raw in enumerate(rows[head + 1 :], start=head + 2):
        values = {
            key: _clean(
                raw[cols[key]] if key in cols and cols[key] < len(raw) else None,
                multiline=key in _LONG,
            )
            for key in _FIELDS
        }
        if not any(values.values()):
            continue
        for key in carry:
            if values[key]:
                carry[key] = values[key]
            else:
                values[key] = carry[key]
        problems, months = _check_row(offset, values, academic_year)
        errors += problems
        parsed.append(_Row(offset, values, months))
    if len(parsed) > MAX_ROWS:
        raise ActionsImportError([f"الصفوف أكثر من الحدّ المسموح ({MAX_ROWS})"])
    errors += _duplicates(parsed)
    if errors:
        shown = errors[:SHOWN_ERRORS]
        if len(errors) > SHOWN_ERRORS:
            shown.append("وأخطاء أخرى")
        raise ActionsImportError(shown)
    return parsed


def _duplicates(parsed: list[_Row]) -> list[str]:
    lines: dict[str, list[int]] = {}
    for row in parsed:
        if row.values["number"]:
            lines.setdefault(row.values["number"], []).append(row.line)
    out = []
    for numbers in lines.values():
        if len(numbers) > 1:
            joined = "، ".join(str(n) for n in numbers)
            out += [f"السطر {n}: رقم الإجراء: مكرر في السطور {joined}" for n in numbers]
    return sorted(out, key=lambda e: int(e.split(":")[0].split()[1]))


def _executor_map(plan: SchoolPlan) -> dict[str, Any]:
    """مسمًّى مطبَّع ← معرّف الموظف؛ ومسمّىً تعارض فيه موظفان لا ربط له."""
    found: dict[str, Any] = {}
    pairs = ExecutorMapping.objects.filter(
        school=plan.school_id, academic_year=plan.academic_year, user__isnull=False
    ).values_list("executor_norm", "user_id")
    for norm, user_id in pairs:
        key = _key(norm)
        found[key] = user_id if found.get(key, user_id) == user_id else None
    return found


def _locked(plan: SchoolPlan) -> SchoolPlan:
    return SchoolPlan.objects.select_for_update().get(pk=plan.pk, school=plan.school_id)


def _sync_months(
    action: SchoolPlanAction,
    wanted: list[date],
    existing: dict[date, SchoolPlanActionMonth],
    user: CustomUser,
    sink: dict[str, list[Any]],
) -> None:
    """الباقي بحالته، والجديدُ بحالة فارغة، والمحذوفُ يُستعاد، والخارجُ يُحذف ناعمًا."""
    now = timezone.now()
    for month in wanted:
        row = existing.get(month)
        if row is None:
            sink["new"].append(
                SchoolPlanActionMonth(
                    school_id=action.school_id,
                    action=action,
                    month=month,
                    created_by=user,
                    updated_by=user,
                )
            )
        elif row.is_deleted:
            row.is_deleted, row.deleted_at, row.updated_by, row.updated_at = False, None, user, now
            sink["changed"].append(row)
    for month, row in existing.items():
        if month not in wanted and not row.is_deleted:
            row.is_deleted, row.deleted_at, row.updated_by, row.updated_at = True, now, user, now
            sink["changed"].append(row)


def _apply(
    plan: SchoolPlan, user: CustomUser, parsed: list[_Row]
) -> tuple[ImportResult, dict[str, list[Any]]]:
    now = timezone.now()
    mapping = _executor_map(plan)
    current = {
        a.number: a for a in SchoolPlanAction.all_objects.filter(plan=plan, school=plan.school_id)
    }
    by_action: dict[Any, dict[date, SchoolPlanActionMonth]] = {}
    for month in SchoolPlanActionMonth.all_objects.filter(action__plan=plan, school=plan.school_id):
        by_action.setdefault(month.action_id, {})[month.month] = month
    new_actions: list[SchoolPlanAction] = []
    changed: list[SchoolPlanAction] = []
    sink: dict[str, list[Any]] = {"new": [], "changed": []}
    created = updated = restored = 0
    seen: set[str] = set()
    # كلُّ منفّذٍ تغيّر ربطُه (قديمُه وجديدُه) يُبطَل مخزنُ رابط «خططي» له
    touched: set[Any] = set()
    for order, row in enumerate(parsed, start=1):
        values = dict(row.values, row_order=order)
        values["executor_user_id"] = mapping.get(_key(values["executor_text"]))
        number = values["number"]
        seen.add(number)
        action = current.get(number)
        if action is None:
            touched.add(values["executor_user_id"])
            action = SchoolPlanAction(
                school_id=plan.school_id, plan=plan, created_by=user, updated_by=user, **values
            )
            new_actions.append(action)
            created += 1
        else:
            dirty = {k: v for k, v in values.items() if getattr(action, k) != v}
            was_deleted = action.is_deleted
            if was_deleted:
                action.is_deleted, action.deleted_at = False, None
                restored += 1
            elif dirty:
                updated += 1
            if dirty or was_deleted:
                touched.update((action.executor_user_id, values["executor_user_id"]))
                for k, v in dirty.items():
                    setattr(action, k, v)
                action.updated_by, action.updated_at = user, now
                changed.append(action)
        _sync_months(action, row.months, by_action.get(action.pk, {}), user, sink)
    removed = 0
    for number, action in current.items():
        if number not in seen and not action.is_deleted:
            action.is_deleted, action.deleted_at = True, now
            action.updated_by, action.updated_at = user, now
            changed.append(action)
            touched.add(action.executor_user_id)
            removed += 1
    if new_actions:
        SchoolPlanAction.objects.bulk_create(new_actions)
    if changed:
        SchoolPlanAction.all_objects.bulk_update(
            changed, [*_FIELDS, "row_order", "executor_user", *_STATE]
        )
    if sink["new"]:
        SchoolPlanActionMonth.objects.bulk_create(sink["new"])
    if sink["changed"]:
        SchoolPlanActionMonth.all_objects.bulk_update(sink["changed"], _STATE)
    _forget_owner(*touched)
    return ImportResult(created, updated, restored, removed)


_STATE = ["is_deleted", "deleted_at", "updated_by", "updated_at"]


def _audit(plan: SchoolPlan, user: CustomUser, result: ImportResult, request: Any) -> None:
    """الحدثُ ومعرّفُ الخطة والأعدادُ الأربعة فقط."""
    AuditLog.log(
        user=user,
        action="update",
        model_name="other",
        object_id=plan.pk,
        object_repr=masked_repr(plan),
        changes={
            "event": "actions_import",
            "created": result.created,
            "updated": result.updated,
            "restored": result.restored,
            "removed": result.removed,
        },
        request=request,
    )


def import_actions(
    plan: SchoolPlan,
    user: CustomUser,
    uploaded_file: Any,
    request: HttpRequest | None = None,
) -> ImportResult:
    """يستورد إجراءات الخطة (كلُّه أو لا شيء) ويعيد أعدادَ ما تغيّر."""
    if not is_content_pilot(plan.code):
        raise ActionsImportError(["هذه الخطة خارج تجربة الإجراءات"])
    parsed = parse_rows(uploaded_file, plan.academic_year)
    with transaction.atomic():
        locked = _locked(plan)
        result = _apply(locked, user, parsed)
    _audit(plan, user, result, request)
    return result


def build_template(plan: SchoolPlan) -> Any:
    """قالبُ Excel بورقتين من اليمين لليسار: «الإجراءات» (العناوين) و«التوقيت» (المرجع)."""
    from openpyxl import Workbook

    wb = Workbook()
    sheet = wb.active
    sheet.title = "الإجراءات"
    sheet.sheet_view.rightToLeft = True
    for col, (_key_, name, *_rest) in enumerate(COLUMNS, start=1):
        safe_cell(sheet, 1, col, name)
    ref = wb.create_sheet("التوقيت")
    ref.sheet_view.rightToLeft = True
    safe_cell(ref, 1, 1, "العبارة")
    safe_cell(ref, 1, 2, "الأشهر")
    row = 2
    for phrase, names in PHRASES.items():
        safe_cell(ref, row, 1, phrase)
        safe_cell(ref, row, 2, "، ".join(names))
        row += 1
    safe_cell(ref, row + 1, 1, "أسماء الأشهر المقبولة")
    safe_cell(ref, row + 1, 2, "، ".join(name for name, _n in MONTH_NAMES))
    return wb
