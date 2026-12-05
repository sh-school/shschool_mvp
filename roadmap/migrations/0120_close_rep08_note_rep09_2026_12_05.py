"""الخارطة (2026-12-05): إغلاق REP-08 بقرار المالك، وملاحظة قياس REP-09 بلا تغيير في حالته (هجرة 0120).

أمرُ المالك (2026-12-05): «أرسل هجرة إغلاق REP-08 وREP-09»، ثم اختار لـ REP-08 «إغلاق بتنازلك»
ولـ REP-09 «يبقى مفتوحًا وأجهّز سكربت تنظيف».

REP-08: يُغلق بتنازل المالك عن شرط «لا فرعٌ فريدٌ محذوف»، ويُضاف إلى pr الأرقامُ الناقصة فقط.
REP-09: تُلحق به ملاحظةُ قياسٍ فقط، ويبقى مفتوحًا بحالته وتقدّمه.

الحقول المحدّثة: REP-08 بـ status وprogress وend_date وnote وpr وupdated_at، وREP-09 بـ note وupdated_at فقط.
لا يتغيّر start_date ولا gate ولا criterion ولا title ولا أي بند آخر.

الحارسةُ: يُعدَّل البندُ إن كان موجودًا وحالتُه ليست «مُغلَق» (done)، وإلّا لا يُمسّ.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
- تعتمد على 0119.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from datetime import date
from typing import Any

from django.db import migrations

STAMP = "[2026-12-05]"
DONE = "done"
PROGRESS_DONE = 100
CLOSE_DATE = date(2026, 12, 5)

# REP-08: يُغلق، وتُضاف إلى الحقل pr الأرقامُ الناقصة فقط دون تكرار.
REP08 = "REP-08"
REP08_PRS = "#1602 #1603 #1604 #1605"
# نصُّ سطر الملاحظة بعد الختم، منسوخٌ حرفيًّا من المواصفة.
REP08_TEXT = (
    "يُغلق بقرار المالك (2026-12-05) باختياره «إغلاق بتنازلك» عن شرط «لا فرعٌ فريدٌ محذوف»: "
    "حلّ محلّه أن كل فرع حُذف محفوظ بتاريخه الكامل في حزمة متحقَّق منها مع قائمة المحذوف ودليل كل فرع. "
    "وبقية المعيار مستوفاة: RK1 دون 40، والمانيفست محفوظ مع الحزم. "
    "**المقيس (2026-12-05):** git for-each-ref refs/heads = 29 فرعًا محليًّا، "
    "وRK1 = 11 في قراءتين متتاليتين (المعيار 70 ثم 40)، وفروع المراجعة 1 (السقف 40). "
    "ما بقي من الفروع: 17 مفتوحة في أشجار عمل و7 في مهلة 48 ساعة، وتتبع REP-09 والصيانة الدورية."
)

# REP-09: ملاحظةُ قياسٍ فقط، بلا تغيير في الحالة أو التقدّم.
REP09 = "REP-09"
# نصُّ سطر الملاحظة بعد الختم، منسوخٌ حرفيًّا من المواصفة.
REP09_TEXT = (
    "قرار المالك (2026-12-05): يبقى البند مفتوحًا حتى تُنظَّف بقايا البيئة "
    "بسكربت يشغّله المالك ويعيد الأدلّة لحظة التنفيذ، ثم يُغلق بمعياره. "
    "**المقيس (2026-12-05):** git worktree list = 30 شجرة، ومرشّحو RK3 = 1 "
    "وهو شجرة جلسة حيّة لا تُزال (الأداة لا تستثني الشجرة الحيّة)؛ "
    "وقواعد بيانات بلا شجرة: 196 لجلسات و12 للاختبار؛ و10 شبكات بلا حاويات؛ "
    "وحاويتان متوقّفتان؛ و3 نسخ .env زائدة. "
    "لكل شجرة من الـ78 المُزالة سجلّ، لكن الدفعة الأولى لم تسجّل فحص الحاويات، "
    "والثانية لم تسجّل آخر نشاط ولا الحاويات. "
    "**باقٍ:** تنظيف القواعد والشبكات والحاويتين، وقرار نسخ .env الزائدة، "
    "و26 شجرة خاملة منها 7 فيها تغييرات غير مودَعة. "
    "لا تغيّر في الحالة أو التقدّم."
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


def close_rep08(item_model: Any) -> list[str]:
    """تُغلق REP-08 إن كان موجودًا وحالتُه ليست «مُغلَق»؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=REP08).exclude(status=DONE).first()
    if item is None:
        return []
    item.status = DONE
    item.progress = PROGRESS_DONE
    # إن كان للبند تاريخُ نهايةٍ سابقٌ يبقى كما هو.
    if item.end_date is None:
        item.end_date = CLOSE_DATE
    item.note = _append_note(item.note, REP08_TEXT)
    item.pr = _add_pr(item.pr, REP08_PRS)
    item.save(update_fields=["status", "progress", "end_date", "note", "pr", "updated_at"])
    return [REP08]


def note_rep09(item_model: Any) -> list[str]:
    """تُلحِق ملاحظةَ القياس بـ REP-09 إن كان موجودًا وحالتُه ليست «مُغلَق»، دون أن تغيّر حالتَه؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=REP09).exclude(status=DONE).first()
    if item is None:
        return []
    new_note = _append_note(item.note, REP09_TEXT)
    if new_note == item.note:
        return []
    item.note = new_note
    item.save(update_fields=["note", "updated_at"])
    return [REP09]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    close_rep08(item_model)
    note_rep09(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0119_close_rep22_2026_12_05"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
