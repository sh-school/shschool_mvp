"""مصدرا البحث الخارجيّ (ext_) في سجلّ مصدر الحقيقة: بصمةُ كلّ ملفّ وسطراه في الفهرس.

البطاقة W-20261205-008: الملفّان لقطتان مؤرَّختان تُضافان حرفيًّا بلا تعديل،
والفهرسُ يُضيف سطرين فقط في جدول «مصادر خارجية مضافة بالبحث (ext_)».

المصدر: AAdocs/ministry_data/2026_2027/ext_attendance_excuse_retention_2026-10-04.md م10
[LEGAL] رقم المادة 10 (قانون 13/2016) وارد في المصدر كملخّص عبر أداة تلخيص لا نصًّا حرفيًّا؛
ولا يختبر هذا الملفُّ أيَّ رقم قانونيّ، بل يتحقّق من البصمة وسطري الفهرس فقط.
"""

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MINISTRY = ROOT / "AAdocs" / "ministry_data" / "2026_2027"
INDEX = MINISTRY / "index.md"

# البصمات المنصوص عليها في المواصفة sot_ext_spec.md
EXPECTED_SHA256 = {
    "ext_attendance_excuse_retention_2026-10-04.md": (
        "f7799a7ece710e6d6adecafef341972063c1f63ed4a856704edf303f8e383ea0"  # pragma: allowlist secret
    ),
    "ext_session_timeout_2026-10-05.md": (
        "46b15fc6436be377e5ac06190f9843d7ecb0ec317ed1e7a29d6938972f4b973f"  # pragma: allowlist secret
    ),
}


def _sha256(path: Path) -> str:
    """بصمة sha256 لبايتات الملف كما هي دون أيّ تحويل نصّي."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_ext_snapshots_match_spec_hashes_byte_for_byte():
    """كلّ لقطةٍ مطابقةٌ لبصمة المواصفة؛ لا تعديل في نصّها."""
    for name, expected in EXPECTED_SHA256.items():
        assert _sha256(MINISTRY / name) == expected, name


def test_index_lists_both_ext_snapshots_in_ext_section():
    """السطران الجديدان في قسم ext_ بعد السطرين القديمين، وبأعمدته الستة."""
    text = INDEX.read_text(encoding="utf-8")
    section = text.split("## مصادر خارجية مضافة بالبحث (ext_)", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("| [ext_")]
    names = [row.split("](", 1)[0].lstrip("| [") for row in rows]
    assert names == [
        "ext_delegation_hr_law_art53_2026-10-23.md",
        "ext_hr_law_2025_amendment_secondment_2026-10-23.md",
        "ext_attendance_excuse_retention_2026-10-04.md",
        "ext_session_timeout_2026-10-05.md",
    ]
    for row in rows:
        assert row.count("|") == 7, row  # ستة أعمدة محاطة بحدّين
