"""الخارطة (2026-12-02): إغلاقُ البند N-076 بعد اكتمال إصدارين مدموجين (طلب المالك 2026-12-02).

اكتمل N-076 (حذف عمود تاريخ الميلاد القديم غير المشفّر) بإصدارين منشورين:
- #1584 أزال الحقل من الكود والحالة بحارسة تحقّق مرّت على الإنتاج، نُشر 2a4a75a.
- #1585 حذف العمود من القاعدة، نُشر 8aff4ed.

حارسةٌ على نمط 0108: لا يُعدَّل البندُ إلا إن كانت حالتُه الآن «يجري» (doing)، وإلّا لا يُمسّ.
- يصير «مُغلَق» (done)، والتقدّمُ 100، وتاريخُ النهاية 2026-12-02.
- تُضاف الطلباتُ #1584 و#1585 إلى حقل الطلب دون تكرار، وإن تجاوز الحقلُ حدّه 64 يبقى كما هو.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- لا يتغيّر أي حقلٍ آخر، ولا البوّابة، ولا أي بندٍ غير N-076.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

import datetime
from typing import Any

from django.db import migrations

STAMP = "[2026-12-02]"
CLOSE_DAY = datetime.date(2026, 12, 2)
CODE = "N-076"
OLD_STATUS = "doing"
NEW_STATUS = "done"
NEW_PROGRESS = 100
# أرقامُ الطلبات المدمجة في البند؛ تُضاف دون تكرارٍ إلى ما هو موجود.
PRS = ("#1584", "#1585")
NOTE = (
    "أُغلق: #1584 أزال الحقل من الكود والحالة بحارسة تحقّق مرّت على الإنتاج، "
    "و#1585 حذف العمود؛ نُشرا 2a4a75a و8aff4ed."
)


def _add_prs(existing: str, tokens: tuple[str, ...]) -> str:
    """تُضيف أرقامَ الطلبات دون تكرارٍ ودون تجاوز حدّ الحقل 64 (وإلّا يبقى الحقلُ كما هو)."""
    joined = " ".join(dict.fromkeys([*existing.split(), *tokens]))
    return joined if len(joined) <= 64 else existing


def sync(item_model: Any) -> list[str]:
    """تُطبّق الإغلاقَ على N-076 إن كان في حالته المتوقَّعة؛ تُرجع رموزَ ما تغيّر (فارغة إن لم يتغيّر شيء)."""
    item = item_model.objects.filter(code=CODE, status=OLD_STATUS).first()
    if item is None or NOTE in item.note:
        return []
    item.status = NEW_STATUS
    item.progress = NEW_PROGRESS
    item.end_date = CLOSE_DAY
    item.note = f"{item.note}\n{STAMP} {NOTE}".strip()
    item.pr = _add_prs(item.pr, PRS)
    item.save(update_fields=["status", "progress", "end_date", "note", "pr", "updated_at"])
    return [CODE]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    sync(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0108_sync_owner_command_closures_2026_12_02"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
