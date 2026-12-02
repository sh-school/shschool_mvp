"""الخارطة (2026-12-02): تسجيلُ نتيجة تقرير تصنيف التشفير في ملاحظة البند CLN-05 (طلب المالك 2026-12-02).

أمرُ المالك: تُسجَّل نتيجةُ تقرير classify_health_record_encryption على الإنتاج سطرَ ملاحظةٍ في CLN-05.
لا تُغيَّر حالةُ البند ولا تقدّمُه ولا تاريخُه ولا طلبُه ولا البوّابة؛ الحقلان المحدّثان: note وupdated_at.

حارسةٌ على نمط 0109: يُعدَّل البندُ إن كانت حالتُه «مُغلَق» (done) (أغلقته 0108)، وإلّا لا يُمسّ.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from typing import Any

from django.db import migrations

STAMP = "[2026-12-02]"
CODE = "CLN-05"
# البندُ يُعدَّل فقط إن كانت حالتُه هذه (أغلقته 0108).
EXPECTED_STATUS = "done"
NOTE = (
    "نتيجة تقرير تصنيف التشفير على الإنتاج: لا قيمة غير مشفّرة ولا مشفّرة مرّتين "
    "ولا مجهولة في حقول السجل الصحي وزيارات العيادة؛ لا حاجة إلى ترحيل."
)
NOTE_LINE = f"{STAMP} {NOTE}"


def sync(item_model: Any) -> list[str]:
    """تُلحِق سطرَ النتيجة بالبند CLN-05 إن كان «مُغلَق»؛ تُرجع رموزَ ما تغيّر (فارغة إن لم يتغيّر شيء)."""
    item = item_model.objects.filter(code=CODE, status=EXPECTED_STATUS).first()
    if item is None or NOTE_LINE in item.note:
        return []
    item.note = f"{item.note}\n{NOTE_LINE}".strip()
    item.save(update_fields=["note", "updated_at"])
    return [CODE]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    sync(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0109_sync_n076_closed_2026_12_02"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
