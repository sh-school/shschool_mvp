"""حارسُ وثيقة اعتماد النشر (REP-22): مساراتُها موجودةٌ، وتذكر كلَّ ملفٍّ من البوّابة الفعليّة، ولا تعود بقايا البروتوكول القديم.

الوثيقةُ `docs/protocols/deployment-signoff.md` تحيل إلى ملفاتٍ بعلامات الشيفرة. أيُّ مسارٍ نسبيٍّ منها يجب أن يوجد
في المستودع، فإن حُذف ملفٌّ أو أُعيدت تسميته سقط هذا الاختبار بدل أن تبقى الوثيقةُ تُحيل إلى لا شيء.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "protocols" / "deployment-signoff.md"

# ملفاتُ المسار الفعليّ كما هي في المستودع؛ كلُّ واحدٍ منها يجب أن تذكره الوثيقة بين علامتَي الشيفرة
MECHANISM_FILES = (
    "docs/governance/flow.md",
    ".github/workflows/quality-gate.yml",
    ".github/workflows/pr-evidence.yml",
    ".github/workflows/pr-approval-head.yml",
    "scripts/deploy_window.py",
    ".claude/rules/deploy-window.md",
    ".github/workflows/deploy-railway.yml",
    ".github/workflows/post-deploy-canary.yml",
    ".github/workflows/rollback.yml",
)

# بقايا البروتوكول القديم (الأقسام الثلاثة والتوقيع اليدويّ وقائمة الخانات) لا يجوز أن تعود
FORBIDDEN_TERMS = (
    "ثلاثة أقسام",
    "three departments",
    "sign-off",
    "signature",
    "توقيع",
    "[ ]",
)

_BACKTICK_RE = re.compile(r"`([^`\n]+)`")
_FILE_SUFFIXES = (".md", ".py", ".yml", ".yaml", ".json", ".sh", ".toml", ".txt")


def _read_doc() -> str:
    """نصُّ الوثيقة بالترميز UTF-8."""
    return DOC.read_text(encoding="utf-8")


def _relative_paths(text: str) -> list[str]:
    """المساراتُ النسبيّةُ بين علامتَي الشيفرة: فيها شرطةٌ مائلةٌ أو تنتهي بلاحقةِ ملفٍّ معروفة.

    تُستثنى مسارات الطرق التي تبدأ بـ`/` مثل `/health/`، والروابط، والأوامر التي فيها مسافة، والأنماط فيها `*` أو `<`.
    """
    found: list[str] = []
    for token in _BACKTICK_RE.findall(text):
        if token.startswith("/") or "://" in token:
            continue
        if " " in token or "*" in token or "<" in token:
            continue
        if "/" in token or token.endswith(_FILE_SUFFIXES):
            found.append(token)
    return found


def test_document_exists() -> None:
    """الوثيقةُ موجودةٌ بالاسم نفسه، لأن change-approval.md و alerting-setup.md تحيلان إليه."""
    assert DOC.is_file(), f"الوثيقة غائبة: {DOC}"


def test_every_relative_path_in_doc_exists() -> None:
    """كلُّ مسارٍ نسبيٍّ تذكره الوثيقة بين علامتَي الشيفرة موجودٌ في المستودع."""
    paths = _relative_paths(_read_doc())
    assert paths, "الوثيقةُ لا تُحيل إلى أيِّ ملفٍّ، فلا تصف المسار"
    missing = [p for p in paths if not (ROOT / p).exists()]
    assert not missing, f"مساراتٌ مذكورةٌ في الوثيقة غير موجودة في المستودع: {missing}"


def test_doc_names_every_mechanism_file() -> None:
    """كلُّ ملفٍّ من البوّابة الفعليّة مذكورٌ في الوثيقة بين علامتَي الشيفرة."""
    text = _read_doc()
    missing = [p for p in MECHANISM_FILES if f"`{p}`" not in text]
    assert not missing, f"ملفاتٌ من المسار غير مذكورة في الوثيقة: {missing}"


def test_doc_has_no_legacy_three_department_protocol() -> None:
    """الوثيقةُ خالية من الأقسام الثلاثة ومن التوقيع اليدويّ وقائمة الخانات."""
    lowered = _read_doc().lower()
    found = [term for term in FORBIDDEN_TERMS if term.lower() in lowered]
    assert not found, f"بقايا بروتوكول الأقسام الثلاثة أو التوقيع اليدويّ في الوثيقة: {found}"
