"""الخارطة (2026-12-07): ملاحظة تقدّم REP-15 بعد #1619 وتمرين النسخ بعبارة جديدة، دون إغلاق البند (هجرة 0122).

أمرُ المالك (2026-12-07): «ملاحظة تقدّم الآن».

REP-15 لا يُغلق: بقي جزء. تصير حالتُه doing إن كانت todo، وإلّا تبقى كما هي.
يُضاف إلى الحقل pr الرقمُ #1619 والرقمُ #1595 إن كان ناقصًا، دون تكرار،
وإن تجاوز الحقل 64 حرفًا يبقى كما هو.

الحقول المحدّثة: status وnote وpr وupdated_at وحدها.
لا يتغيّر progress ولا start_date ولا end_date ولا gate ولا criterion ولا title ولا lane،
ولا أي بند آخر.

الحارسةُ: يُعدَّل البندُ إن كان موجودًا وحالتُه ليست «مُغلَق» (done)، وإلّا لا يُمسّ.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
- تعتمد على 0121.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from typing import Any

from django.db import migrations

STAMP = "[2026-12-07]"
TODO = "todo"
DOING = "doing"
DONE = "done"

# REP-15: يبقى مفتوحًا، ويُضاف إلى الحقل pr الرقمان الناقصان فقط.
REP15 = "REP-15"
REP15_PRS = "#1619 #1595"
# نصُّ سطر الملاحظة بعد الختم، منسوخٌ حرفيًّا من المواصفة.
REP15_TEXT = (
    "#1619: وظيفة النسخ تفشل صراحةً إن غابت وجهة R2 أو دور القراءة فقط، "
    "وأداة قياس RK10 (scripts/measure_rk10.py)، مع اختبارات ووثائق. "
    "**المقيس (2026-12-07):** نسخة يدوية مساء 2026-12-06 بدور القراءة فقط وعبارة تشفير جديدة، "
    "وتمرين استعادة يدوي ناجح عليها، وأكّد المالك فكّها على جهازه؛ "
    "وحُذفت خمسة أسرار نسخ قديمة من مستوى المستودع، وسياسة فروع البيئة backup هي main وحدها. "
    "**لم يُقَس** RK10 بعد: بقي في المستودع سرّ نسخ واحد يُحذف في 2026-12-14 "
    "بعد سبع نسخ ليلية بالعبارة الجديدة، وقراءة أسرار المنظّمة تحتاج صلاحية. "
    "**باقٍ:** حذفه، وRK10 = 0 بالأداة، ثم الإغلاق."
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


def note_rep15(item_model: Any) -> list[str]:
    """تُحدّث REP-15 إن كان موجودًا وحالتُه ليست «مُغلَق»؛ تُرجع رموزَ ما تغيّر.

    لا تُحفظ الصفوف إلّا إن تغيّر شيء، فإعادةُ التشغيل لا تُحدِث أيَّ كتابة.
    """
    item = item_model.objects.filter(code=REP15).exclude(status=DONE).first()
    if item is None:
        return []
    before = (item.status, item.note, item.pr)
    # todo تصير doing، وغيرها يبقى كما هو.
    if item.status == TODO:
        item.status = DOING
    item.note = _append_note(item.note, REP15_TEXT)
    item.pr = _add_pr(item.pr, REP15_PRS)
    if (item.status, item.note, item.pr) == before:
        return []
    item.save(update_fields=["status", "note", "pr", "updated_at"])
    return [REP15]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    note_rep15(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0121_close_rep16_2026_12_06"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
