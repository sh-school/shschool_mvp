"""الخارطة (2026-11-30): إغلاقُ خمسةِ بنود بقرار المالك المباشر (طلب المالك، 2026-11-30).

البنودُ كانت شرطُها الباقي معاينةَ المالك، وقد عاينها على الإنتاج.
حارسةٌ على نمط 0103: تُغلق بندًا فقط إن طابقت حالتُه «قيد التنفيذ» وتقدّمُه المتوقَّع بالضبط.
- الحالةُ تصير «مُغلَق»، والتقدّمُ 100، وتاريخُ النهاية 2026-11-30.
- تُلحَق بالملاحظة جملةُ الإغلاق مرّةً واحدة فقط.
- إن خالف البندُ المتوقَّعَ فلا يُلمس، وكذلك أيُّ بندٍ آخر.
لا تنفيذَ لأيّ بند، ولا يُنشأ بندٌ جديد.
**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

import datetime
from typing import Any

from django.db import migrations

CLOSE_DAY = datetime.date(2026, 11, 30)
# علامةُ الملاحظة: إن وُجدت في الملاحظة فلا تُلحَق مرّةً أخرى.
NOTE_MARK = "أُغلق بقرار المالك المباشر"
NOTE = (
    f"[{CLOSE_DAY.isoformat()}] {NOTE_MARK} بعد معاينة على الإنتاج "
    "(حاسوب ومحاكاة عرض 375 في المتصفح؛ لا جهاز لمس حقيقي)."
)
EXPECTED_STATUS = "doing"
CLOSED_STATUS = "done"
CLOSED_PROGRESS = 100

# المواصفاتُ: الرمزُ، والتقدّمُ المتوقَّعُ قبل الإغلاق.
ITEMS: tuple[dict[str, Any], ...] = (
    {"code": "QCC-01", "expected": 83},
    {"code": "QCC-01b", "expected": 80},
    {"code": "VI-30a", "expected": 83},
    {"code": "N-045", "expected": 83},
    {"code": "N-047", "expected": 80},
)


def close_item(item_model: Any, spec: dict[str, Any]) -> bool:
    """تُغلق بندًا واحدًا إن طابق متوقّعه؛ تُرجع True إن تغيّر.

    الملاحظةُ تُلحَق مرّةً واحدة فقط، فإعادةُ التشغيل لا تكرّرها.
    """
    item = item_model.objects.filter(
        code=spec["code"],
        status=EXPECTED_STATUS,
        progress=spec["expected"],
    ).first()
    if item is None:
        return False
    item.status = CLOSED_STATUS
    item.progress = CLOSED_PROGRESS
    item.end_date = CLOSE_DAY
    if NOTE_MARK not in item.note:
        item.note = f"{item.note}\n{NOTE}".strip()
    item.save(update_fields=["status", "progress", "end_date", "note", "updated_at"])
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
        ("roadmap", "0103_sync_clinic_progress_2026_11_30"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
