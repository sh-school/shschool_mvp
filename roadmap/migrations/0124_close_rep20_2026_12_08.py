"""الخارطة (2026-12-08): إغلاق REP-20 تمرين التراجع وتسجيل RK9 = 1 (هجرة 0124).

أمرُ المالك (2026-12-08): إغلاق REP-20 بعد دمج #1629 والتمرين، وتسجيل RK9 = 1.

REP-20: يُغلق (status = done وprogress = 100)، وend_date يبقى إن وُجد وإلّا يصير 2026-12-08،
ويُضاف #1629 إلى pr دون تكرار، ويُلحَق سطرُ الملاحظة مرّةً واحدةً.
RK9: يصير current = 1 وmeasured_at = 2026-12-08، وتُسجَّل نقطةٌ واحدةٌ في السجلّ،
ويُلحَق مرجعُ التمرين بالمصدر مرّةً واحدةً.

الحارسةُ: REP-20 يُعدَّل إن كان موجودًا وليس «مُغلَق»، وRK9 يُعدَّل إن كانت قيمتُه فارغةً أو أقل من 1.
لا يتغيّر أيُّ بندٍ أو مؤشّرٍ آخر، ولا start_date ولا gate ولا criterion ولا title ولا deps.
العكس: لا شيء (noop).
تعتمد على 0123.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from datetime import date
from typing import Any

from django.db import migrations

STAMP = "[2026-12-08]"
DONE = "done"
PROGRESS_DONE = 100
CLOSE_DATE = date(2026, 12, 8)
SOURCE_MAX = 255

# REP-20: يُغلق، ويُضاف إلى الحقل pr الرقمُ #1629 إن كان ناقصًا.
REP20 = "REP-20"
REP20_PR = "#1629"
# نصُّ سطر الملاحظة بعد الختم، منسوخٌ حرفيًّا من المواصفة.
REP20_TEXT = (
    "يُغلق بأمر المالك 2026-12-08: لا ${{ inputs.* }} داخل run: في مسارات العمل، "
    "ويحرسه اختبار في tests/test_ci_gates_are_honest.py (#1629)؛ "
    "وrollback.yml يقبل base_branch (main أو drill/* وحده) لتمرين بلا أثر على الإنتاج. "
    "**المقيس (2026-12-08):** تمرين كامل على فرع drill/ نجح في 16 ثانية "
    "(فرع تراجع شجرته شجرة الهدف حرفيًّا)، وتحقّق verify_only من /health/ نجح في 7 ثوانٍ، "
    "وكلاهما تشغيل لـrollback.yml عنوانه يبدأ بـ«تمرين»، وحُذف فرعا التمرين؛ فـRK9 = 1. "
    "**انحرافان عن العنوان بقرار المالك:** طلب التراجع يفتحه إنسان من رابط في ملخّص التشغيل، "
    "لأن إعداد المستودع يمنع Actions من إنشاء الطلبات (بدل GitHub App)؛ "
    "ولا وسم «نشر-عاجل» تلقائيًّا لأنه بيد المالك (قراره 2026-12-06). "
    "**لم يُجرَّب:** تراجع فعلي على الإنتاج."
)

# RK9: يُسجَّل current = 1 بتاريخ القياس، ويُلحَق مرجعُ التمرين بالمصدر.
RK9 = "RK9"
RK9_MIN = 1
RK9_VALUE = 1
RK9_DATE = date(2026, 12, 8)
RK9_SOURCE = "تمرين 2026-12-08، #1629"  # تُضاف الأقواسُ في _with_source


def _add_pr(existing: str, token: str) -> str:
    """تُضيف أرقامَ الطلبات الناقصةَ فقط دون تكرار، ودون تجاوز حدّ الحقل 64 (وإلّا يبقى الحقلُ كما هو)."""
    if not token:
        return existing
    present = existing.split()
    missing = [part for part in token.split() if part not in present]
    if not missing:
        return existing
    joined = " ".join([*present, *missing])
    return joined if len(joined) <= 64 else existing


def _append_note(note: str, text: str) -> str:
    """تُلحِق سطرَ الملاحظة بعد الختم مرّةً واحدةً فقط؛ إعادةُ التشغيل لا تكرّره."""
    line = f"{STAMP} {text}"
    return note if line in note else f"{note}\n{line}".strip()


def _record(kpi: Any, value: float, measured_date: date) -> None:
    """تكتب قياسَ تاريخِه الفعليّ في السجلّ: تستبدل نقطةَ ذلك اليوم إن وُجدت، وإلّا تُلحقها."""
    day = measured_date.isoformat()
    history = [point for point in (kpi.history or []) if point.get("d") != day]
    history.append({"d": day, "v": value})
    kpi.current, kpi.measured_at, kpi.history = value, measured_date, history


def _with_source(kpi: Any, note: str) -> str:
    """تُلحق مرجعَ القياس بالمصدر دون تكرارٍ وبحدّ الحقل 255؛ عند التجاوز تُسقط أقدمَ مرجعٍ بين قوسين من
    المصدر القديم (لا القياسَ الجديد) حتى يتّسع، فلا يبقى قياسٌ بلا مرجعٍ صامتاً."""
    if not note:
        return kpi.source
    if note in kpi.source:
        return kpi.source
    candidate = f"{kpi.source} ({note})".strip()
    if len(candidate) <= SOURCE_MAX:
        return candidate
    base = kpi.source
    while True:
        start = base.find("(")
        end = base.find(")", start)
        if start == -1 or end == -1:
            break
        base = (base[:start] + base[end + 1 :]).strip()
        candidate = f"{base} ({note})".strip() if base else f"({note})"
        if len(candidate) <= SOURCE_MAX:
            return candidate
    return f"({note})"[:SOURCE_MAX]


def close_rep20(item_model: Any) -> list[str]:
    """تُغلق REP-20 إن كان موجودًا وحالتُه ليست «مُغلَق»؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=REP20).exclude(status=DONE).first()
    if item is None:
        return []
    item.status = DONE
    item.progress = PROGRESS_DONE
    # إن كان للبند تاريخُ نهايةٍ سابقٌ يبقى كما هو.
    if item.end_date is None:
        item.end_date = CLOSE_DATE
    item.note = _append_note(item.note, REP20_TEXT)
    item.pr = _add_pr(item.pr, REP20_PR)
    item.save(update_fields=["status", "progress", "end_date", "note", "pr", "updated_at"])
    return [REP20]


def record_rk9(kpi_model: Any) -> list[str]:
    """تُسجّل RK9 = 1 إن كان موجودًا وقيمتُه فارغةٌ أو أقل من 1؛ تُرجع رموزَ ما تغيّر."""
    kpi = kpi_model.objects.filter(code=RK9).first()
    if kpi is None or (kpi.current is not None and kpi.current >= RK9_MIN):
        return []
    _record(kpi, RK9_VALUE, RK9_DATE)
    kpi.source = _with_source(kpi, RK9_SOURCE)
    kpi.save(update_fields=["current", "measured_at", "history", "source", "updated_at"])
    return [RK9]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    kpi_model = apps.get_model("roadmap", "RoadmapKpi")
    # قاعدةٌ بلا بنود ولا مؤشّرات (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists() and not kpi_model.objects.exists():
        return
    close_rep20(item_model)
    record_rk9(kpi_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0123_sync_rep13_rep15_2026_12_07"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
