"""الخارطة (2026-12-09): إغلاق REP-02 بتنازل، وحسم RD4، وملاحظة PUL-01 برقم #1633 (هجرة 0126).

أمرُ المالك (2026-12-09): بعد أن أضاف ملحقَ التقييم بعد الإغلاق في /breach/ (#1631)،
يُغلق REP-02 بتنازل على نمط REP-08 (هجرة 0120)، ويُحسم RD4، وتُلحق بـPUL-01 ملاحظةُ الدمج #1633.

REP-02: يُغلق (status = done وprogress = 100)، وend_date يبقى إن وُجد وإلّا يصير 2026-12-09،
ويُضاف #1631 إلى pr دون تكرار، ويُلحَق سطرُ الملاحظة مرّةً واحدةً.
RD4: يصير decided وdecision_date = 2026-12-09، ويُلحَق سطرُ التوصية مرّةً واحدةً.
PUL-01: إن كان todo يصير doing، ويُضاف #1633 إلى pr دون تكرار، ويُلحَق سطرُ الملاحظة مرّةً واحدةً،
وprogress لا يتغيّر.

الحارسةُ: REP-02 وPUL-01 يُعدَّلان إن كانا موجودين وليسا «مُغلَق»، وRD4 يُعدَّل إن كان موجودًا ومفتوحًا.
لا يتغيّر أيُّ بندٍ أو قرارٍ آخر، ولا start_date ولا gate ولا criterion ولا title ولا lane.
العكس: لا شيء (noop). تعتمد على 0125.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from datetime import date
from typing import Any

from django.db import migrations

STAMP = "[2026-12-09]"
DONE = "done"
TODO = "todo"
DOING = "doing"
DECISION_OPEN = "open"
DECISION_DECIDED = "decided"
PROGRESS_DONE = 100
CLOSE_DATE = date(2026, 12, 9)

# REP-02: يُغلق بتنازل، ويُضاف إلى الحقل pr الرقمُ #1631 إن كان ناقصًا.
REP02 = "REP-02"
REP02_PR = "#1631"
# نصُّ سطر الملاحظة بعد الختم، منسوخٌ حرفيًّا من المواصفة.
REP02_TEXT = (
    "يُغلق بقرار المالك بتنازل عن شرط «ضمن مهلة المنصّة»: سجلّ /breach/ أُغلق في 2026-09-28 "
    "بلا تقييم موقَّع ولا قرار إخطار، والمنصّة لا تعدّل السجلّ المغلق ولا تعيد فتحه. "
    "حلّ محلّهما ملحق التقييم بعد الإغلاق (#1631)، أضافه المالك موقَّعًا في 2026-12-09 "
    "بقرار الإخطار ومبرّره. وبقية المعيار مستوفاة: سجلّ بوقت الاكتشاف الفعلي، وتقييم موقَّع، "
    "وقرار مبرَّر. التفصيل في /breach/ لا هنا."
)

# RD4: يُحسم، ونصُّ التوصية بعد الختم منسوخٌ حرفيًّا من المواصفة.
RD4 = "RD4"
RD4_TEXT = (
    "حُسم بقرار المالك بصفته مسؤول حماية البيانات، مسجَّلًا موقَّعًا في ملحق التقييم بعد الإغلاق "
    "في /breach/ (#1631)؛ القرار ومبرّره هناك لا هنا."
)

# PUL-01: يُضاف إلى pr الرقمُ #1633، ونصُّ الملاحظة بعد الختم منسوخٌ حرفيًّا من المواصفة.
PUL01 = "PUL-01"
PUL01_PR = "#1633"
PUL01_TEXT = (
    "دُمج #1633 ونُشر في 2026-12-08: تطبيق pulse بنماذجه، وهجرة RLS، وسياسة الاحتفاظ، "
    "واختبارات الأساس وحارس عدم ربط الهويّة. يبقى التحقّق من بقية المعيار بندًا بندًا قبل الإغلاق."
)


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


def close_rep02(item_model: Any) -> list[str]:
    """تُغلق REP-02 بتنازل إن كان موجودًا وحالتُه ليست «مُغلَق»؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=REP02).exclude(status=DONE).first()
    if item is None:
        return []
    item.status = DONE
    item.progress = PROGRESS_DONE
    # إن كان للبند تاريخُ نهايةٍ سابقٌ يبقى كما هو.
    if item.end_date is None:
        item.end_date = CLOSE_DATE
    item.note = _append_note(item.note, REP02_TEXT)
    item.pr = _add_pr(item.pr, REP02_PR)
    item.save(update_fields=["status", "progress", "end_date", "note", "pr", "updated_at"])
    return [REP02]


def decide_rd4(decision_model: Any) -> list[str]:
    """تحسم RD4 إن كان موجودًا وحالتُه «مفتوح»؛ تُرجع رموزَ ما تغيّر."""
    decision = decision_model.objects.filter(code=RD4, status=DECISION_OPEN).first()
    if decision is None:
        return []
    decision.status = DECISION_DECIDED
    decision.decision_date = CLOSE_DATE
    decision.recommendation = _append_note(decision.recommendation, RD4_TEXT)
    decision.save(update_fields=["status", "decision_date", "recommendation", "updated_at"])
    return [RD4]


def note_pul01(item_model: Any) -> list[str]:
    """تُلحِق برقم الدمج والملاحظة بـPUL-01 إن كان موجودًا وليس «مُغلَق»، وتُحوّل «لم يبدأ» إلى «قيد التنفيذ»؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=PUL01).exclude(status=DONE).first()
    if item is None:
        return []
    status = DOING if item.status == TODO else item.status
    pr = _add_pr(item.pr, PUL01_PR)
    note = _append_note(item.note, PUL01_TEXT)
    if (status, pr, note) == (item.status, item.pr, item.note):
        return []
    item.status, item.pr, item.note = status, pr, note
    # progress لا يتغيّر.
    item.save(update_fields=["status", "note", "pr", "updated_at"])
    return [PUL01]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    decision_model = apps.get_model("roadmap", "RoadmapDecision")
    # قاعدةٌ بلا بنود ولا قرارات (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists() and not decision_model.objects.exists():
        return
    close_rep02(item_model)
    decide_rd4(decision_model)
    note_pul01(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0125_owner_decisions_2026_12_08"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
