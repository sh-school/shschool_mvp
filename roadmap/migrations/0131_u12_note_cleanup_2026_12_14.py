"""الخارطة (2026-12-14): حذف سطر «لم يبدأ» القديم من ملاحظة U-12 (هجرة 0131).

أمرُ المالك (2026-12-14): ملاحظةُ U-12 على الإنتاج تبدأ بسطر قديم نصّه «لم يبدأ»
يناقض حالتَه (قيد التنفيذ منذ الهجرة 0130). يُحذف هذا السطر وحده.

الحارسة: تُعدَّل ملاحظةُ U-12 فقط، وتُحذف منها السطورُ التي تساوي «لم يبدأ» بعد strip().
- سطرٌ يحوي العبارةَ ضمن كلامٍ أطول لا يُحذف.
- تبقى بقيةُ السطور بنصّها وترتيبها ونهاياتها، وتُزال نهاياتُ الأسطر الفارغة من أوّل الملاحظة وآخرها فقط.
- إن لم يوجد سطرٌ مطابق: لا حفظ، فلا يتغيّر updated_at.
- عند الحفظ: note وupdated_at فقط. لا يتغيّر أي حقل آخر ولا أي بند آخر.
- قاعدةٌ بلا بنود: لا شيء.
- تعتمد على 0130_sync_u12_card1_2026_12_14.
"""

from typing import Any

from django.db import migrations

U12 = "U-12"
# السطر القديم المراد حذفه، ويُقارَن بعد strip().
STALE_LINE = "لم يبدأ"


def _strip_stale_lines(note: str) -> tuple[str, bool]:
    """تُسقط السطورَ المطابقة مع نهاياتها، وتُرجع الملاحظةَ وهل حُذف شيء."""
    kept = [line for line in note.splitlines(keepends=True) if line.strip() != STALE_LINE]
    if len(kept) == len(note.splitlines(keepends=True)):
        return note, False
    # تُزال نهايات الأسطر الفارغة من أوّل الملاحظة وآخرها فقط.
    return "".join(kept).strip("\r\n"), True


def clean_u12(item_model: Any) -> list[str]:
    """تُنظّف ملاحظة U-12 إن وُجد فيها السطر القديم؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=U12).first()
    if item is None:
        return []
    new_note, changed = _strip_stale_lines(item.note)
    # لا سطر مطابق: لا حفظ إطلاقًا.
    if not changed:
        return []
    item.note = new_note
    item.save(update_fields=["note", "updated_at"])
    return [U12]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُنظَّف.
    if not item_model.objects.exists():
        return
    clean_u12(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0130_sync_u12_card1_2026_12_14"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
