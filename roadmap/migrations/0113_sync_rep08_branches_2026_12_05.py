"""الخارطة (2026-12-05): ملاحظةُ REP-08 بعد الدفعة الثانية من حذف الفروع المحلية (أمر المالك 2026-12-05).

أمرُ المالك: تُسجَّل في البند المفتوح REP-08 ملاحظةٌ واحدة بالدفعة الثانية من حذف الفروع المحلية.
لا يُغلق البند: لا يزال فوق المعيار. لا يُضاف شيءٌ إلى الحقل pr.
الحقول المحدّثة: note وupdated_at فقط.

الحارسةُ: يُعدَّل البندُ إن كان موجودًا وحالتُه ليست «مُغلَق» (done)، وإلّا لا يُمسّ.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from typing import Any

from django.db import migrations

STAMP = "[2026-12-05]"
# حالةُ البند المُغلَق: البندُ بهذه الحالة لا يُمسّ.
DONE = "done"
# البندُ الوحيد: REP-08، وسطرُ ملاحظته بعد الختم (لا طلبَ له فلا يُضاف إلى pr شيء).
ITEMS: tuple[tuple[str, str], ...] = (
    (
        "REP-08",
        "حُذفت دفعة ثانية من 88 فرعًا محليًّا مثبتًا دمجها بإذن المالك (74 طرفها رأس طلب مدموج، و14 سلف لـ main)، "
        "بعد حزمة احتياطية وقائمة بالمحذوف، وأعادت الأداة التحقّق من كل فرع لحظة الحذف فلم ترفض شيئًا. "
        "**المقيس (2026-12-05):** git for-each-ref refs/heads = 257 فرعًا محليًّا (346 في 12-04، والمعيار 70 ثم 40). "
        "**باقٍ:** 95 فرعًا مفتوحًا في أشجار عمل (79 منها محتواه في main، وهي من REP-09)، "
        "و154 فرعًا فيها تغييرات ليست في main تحتاج مراجعة، و7 في مهلة 48 ساعة. "
        "لا تغيّر في الحالة أو التقدّم.",
    ),
)


def sync(item_model: Any) -> list[str]:
    """تُلحِق سطرَ الملاحظة بكلّ بندٍ موجودٍ حالتُه ليست «مُغلَق» ولم يُلحَق به السطرُ من قبل؛ تُرجع رموزَ ما تغيّر."""
    changed: list[str] = []
    for code, text in ITEMS:
        item = item_model.objects.filter(code=code).exclude(status=DONE).first()
        if item is None:
            continue
        line = f"{STAMP} {text}"
        if line in item.note:
            continue
        item.note = f"{item.note}\n{line}".strip()
        item.save(update_fields=["note", "updated_at"])
        changed.append(code)
    return changed


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    sync(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0112_sync_rep_items_2026_12_04"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
