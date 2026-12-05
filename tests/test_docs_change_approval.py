"""حارسُ وثيقة بروتوكول اعتماد التغييرات (REP-22): لا يعود سطرُ «الأقسام الثلاثة» إلى قائمة التنفيذ.

قرارُ المالك 2026-12-05: حذف سطر الأقسام وحده من قائمة التنفيذ (الخطوة 6)، لأن البوّابة الفعليّة
صارت موصوفةً في `docs/protocols/deployment-signoff.md` بلا أقسام. الاختبارُ يمنع عودةَ السطر،
ويتحقّق من أنّ الوثيقة ما زالت تحيل إلى وثيقة اعتماد النشر.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "protocols" / "change-approval.md"
SIGNOFF_REF = "deployment-signoff.md"

# نصوص سطر الأقسام الثلاثة المحذوف، بالإنجليزية والعربية؛ أيُّ منها يعني أنّ السطر عاد
REMOVED_PHRASES = (
    "All 3 departments",
    "الأقسام الثلاثة",
)


def _read_doc() -> str:
    """نصُّ الوثيقة بالترميز UTF-8."""
    return DOC.read_text(encoding="utf-8")


def test_document_exists() -> None:
    """الوثيقةُ موجودةٌ بالمسار نفسه."""
    assert DOC.is_file(), f"الوثيقة غائبة: {DOC}"


def test_three_departments_line_is_removed() -> None:
    """سطرُ «الأقسام الثلاثة» محذوفٌ من الوثيقة بنصّيه الإنجليزيّ والعربيّ."""
    text = _read_doc()
    found = [phrase for phrase in REMOVED_PHRASES if phrase.lower() in text.lower()]
    assert not found, f"سطرُ الأقسام الثلاثة ما زال في الوثيقة: {found}"


def test_document_still_references_deployment_signoff() -> None:
    """الوثيقةُ ما زالت تحيل إلى `deployment-signoff.md` (الإحالةُ في الخطوة 6 باقية)."""
    assert SIGNOFF_REF in _read_doc(), "الوثيقةُ لم تعد تحيل إلى deployment-signoff.md"
