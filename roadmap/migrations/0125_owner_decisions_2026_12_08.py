"""الخارطة (2026-12-08): قرارات المالك في SCH-13 وU-23 وPUL-04 (هجرة 0125).

أوامرُ المالك (2026-12-08):
- SCH-13 يُؤجَّل: المدرسة تعمل على جدول aSc، والمنصّة تطابقه ولا تولّد جدولًا.
- U-23 يبدأ بعد اختبارات الفصل الأول، ويُحدَّد موعده في يناير 2027.
- PUL-04 تُرفع بوّابتها (gate = "") بإذنه بمدخلَي Beat والرايات مطفأة.

SCH-13: يصير status = deferred إن لم يكن done ولا deferred، ويُلحَق سطرُ الملاحظة مرّةً واحدةً.
U-23: يُلحَق سطرُ الملاحظة وحدَه مرّةً واحدةً إن لم يكن done؛ لا يتغيّر status ولا التواريخ.
PUL-04: يصير gate فارغًا إن كان owner، ويُلحَق سطرُ الملاحظة مرّةً واحدةً.

لا يتغيّر title ولا criterion ولا lane ولا deps ولا pr، ولا أيُّ بندٍ آخر.
العكس: لا شيء (noop). تعتمد على 0124.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from typing import Any

from django.db import migrations

STAMP = "[2026-12-08]"
DONE = "done"
DEFERRED = "deferred"
OWNER_GATE = "owner"

# SCH-13: يُؤجَّل، ونصُّ الملاحظة بعد الختم منسوخٌ حرفيًّا من المواصفة.
SCH13 = "SCH-13"
SCH13_TEXT = (
    "يؤجَّل بقرار المالك 2026-12-08: المدرسة تعمل على جدول aSc والمنصّة تطابقه "
    "ولا تولّد جدولًا، فمحلّل التوليد غير مطلوب الآن؛ ويُستأنف بقرار منه."
)

# U-23: سطرُ ملاحظة وحده، ولا يتغيّر status ولا التواريخ.
U23 = "U-23"
U23_TEXT = (
    "قرار المالك 2026-12-08: يبدأ بعد اختبارات الفصل الأول، فلا تغيير في منطق الأحكام "
    "أثناء رصد النتائج؛ ويُحدَّد موعده في يناير 2027."
)

# PUL-04: تُرفع البوّابة (gate = فارغ)، ونصُّ الملاحظة منسوخٌ حرفيًّا من المواصفة.
PUL04 = "PUL-04"
PUL04_TEXT = (
    "إذن المالك 2026-12-08 بمدخلَي Beat الجديدين وبالرايات مطفأةً حتى أمره الصريح "
    "بالتشغيل، فرُفعت البوّابة؛ ويبقى معتمدًا على PUL-01."
)


def _append_note(note: str, text: str) -> str:
    """تُلحِق سطرَ الملاحظة بعد الختم مرّةً واحدةً فقط؛ إعادةُ التشغيل لا تكرّره."""
    line = f"{STAMP} {text}"
    return note if line in note else f"{note}\n{line}".strip()


def defer_sch13(item_model: Any) -> list[str]:
    """تُؤجِّل SCH-13 إن كان موجودًا وحالتُه ليست «مُنجَز» ولا «مؤجّل»؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=SCH13).exclude(status__in=[DONE, DEFERRED]).first()
    if item is None:
        return []
    item.status = DEFERRED
    # لا يُمسّ progress ولا start_date ولا end_date.
    item.note = _append_note(item.note, SCH13_TEXT)
    item.save(update_fields=["status", "note", "updated_at"])
    return [SCH13]


def note_u23(item_model: Any) -> list[str]:
    """تُلحِق سطرَ الملاحظة لـU-23 إن كان موجودًا وليس «مُنجَزًا»؛ لا تغيير في الحالة ولا التواريخ."""
    item = item_model.objects.filter(code=U23).exclude(status=DONE).first()
    if item is None:
        return []
    note = _append_note(item.note, U23_TEXT)
    if note == item.note:
        return []
    item.note = note
    item.save(update_fields=["note", "updated_at"])
    return [U23]


def lift_pul04_gate(item_model: Any) -> list[str]:
    """تُفرِّغ بوّابة PUL-04 إن كانت «owner»، وتُلحِق سطرَ الملاحظة؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=PUL04, gate=OWNER_GATE).first()
    if item is None:
        return []
    item.gate = ""
    item.note = _append_note(item.note, PUL04_TEXT)
    item.save(update_fields=["gate", "note", "updated_at"])
    return [PUL04]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    defer_sch13(item_model)
    note_u23(item_model)
    lift_pul04_gate(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0124_close_rep20_2026_12_08"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
