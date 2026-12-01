"""الخارطة (2026-12-01): إغلاقُ بندين بقرار المالك المباشر وتصحيحُ نصّيهما (أمر المالك، 2026-12-01).

حارسةٌ على نمط 0104: تُغلق بندًا فقط إن طابقت حالتُه «قيد التنفيذ» وتقدّمُه المتوقَّع بالضبط (90).
- الحالةُ تصير «مُغلَق»، والتقدّمُ 100، وتاريخُ النهاية 2026-12-01.
- يُستبدل النصُّ القديمُ بالجديد في الحقول المحدّدة إن وُجد، وإن غاب فلا يتغيّر النصّ ويمضي الإغلاق.
- تُلحَق بالملاحظة جملةُ الإغلاق مرّةً واحدة فقط.
- إن خالف البندُ المتوقَّعَ فلا يُلمس، وكذلك أيُّ بندٍ آخر.
لا تنفيذَ لأيّ بند، ولا يُنشأ بندٌ جديد.
**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

import datetime
from typing import Any

from django.db import migrations

CLOSE_DAY = datetime.date(2026, 12, 1)
EXPECTED_STATUS = "doing"
EXPECTED_PROGRESS = 90
CLOSED_STATUS = "done"
CLOSED_PROGRESS = 100

# المواصفاتُ: الرمزُ، وجملةُ الملاحظة (علامتُها نصُّها كاملًا)، واستبدالاتُ النصّ (الحقل، القديم، الجديد).
ITEMS: tuple[dict[str, Any], ...] = (
    {
        "code": "QCC-09",
        "note": (
            f"[{CLOSE_DAY.isoformat()}] أُغلق بقرار المالك المباشر: "
            "اعتُمدت خمس مجموعات لا ست وصُحّح العنوان والمعيار."
        ),
        "replace": (
            ("title", "ستُّ مجموعاتٍ", "خمسُ مجموعاتٍ"),
            ("criterion", "ستُّ مجموعاتٍ", "خمسُ مجموعاتٍ"),
        ),
    },
    {
        "code": "N-050",
        "note": (
            f"[{CLOSE_DAY.isoformat()}] أُغلق بقرار المالك المباشر بعد معاينته PDF على الإنتاج: "
            "التوقيع بالاسم وحده (#1352) وصُحّح المعيار."
        ),
        "replace": (("criterion", "الاسمُ ووقتُ الدوحة", "الاسمُ وحده"),),
    },
)


def close_item(item_model: Any, spec: dict[str, Any]) -> bool:
    """تُغلق بندًا واحدًا إن طابق متوقّعه؛ تُرجع True إن تغيّر.

    الاستبدالُ يمرّ على الحقول المحدّدة فقط، وما غاب منه يُترك كما هو.
    الملاحظةُ تُلحَق مرّةً واحدة فقط، فإعادةُ التشغيل لا تكرّرها.
    """
    item = item_model.objects.filter(
        code=spec["code"],
        status=EXPECTED_STATUS,
        progress=EXPECTED_PROGRESS,
    ).first()
    if item is None:
        return False
    fields = ["status", "progress", "end_date", "note", "updated_at"]
    item.status = CLOSED_STATUS
    item.progress = CLOSED_PROGRESS
    item.end_date = CLOSE_DAY
    for field, old, new in spec["replace"]:
        text = getattr(item, field)
        if old in text:
            setattr(item, field, text.replace(old, new))
            fields.append(field)
    if spec["note"] not in item.note:
        item.note = f"{item.note}\n{spec['note']}".strip()
    item.save(update_fields=fields)
    return True


def sync(item_model: Any) -> list[str]:
    """تُغلق البنودَ المطابقة؛ تُرجع رموزَ ما تغيّر."""
    return [spec["code"] for spec in ITEMS if close_item(item_model, spec)]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    sync(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0105_sync_unsynced_merged_2026_11_30"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
