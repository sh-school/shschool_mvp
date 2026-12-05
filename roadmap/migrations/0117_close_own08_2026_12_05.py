"""الخارطة (2026-12-05): إغلاق OWN-08 بقرار المالك (هجرة 0117).

أمرُ المالك (2026-12-05): يُغلَق البند OWN-08 «تأكيد تصنيف الغياب إخطارًا إلزاميًّا»
بقرار المالك بصفته مسؤول حماية البيانات: إخطار الغياب إلزاميّ بنصّ دليل الوزارة.
شرطُ الإغلاق منذ D-04 (2026-09-25): نصٌّ من دليل الوزارة وتأكيدٌ مسجَّل، وقد تحقّقا في 2026-12-05.

الحقول المحدّثة: status وprogress وend_date وnote وupdated_at فقط.
لا تتغيّر الحقول pr وstart_date وgate وcriterion وtitle، ولا أي بند آخر أو قرار (D-04 كما هو).

الحارسةُ: يُعدَّل البندُ إن كان موجودًا وحالتُه «todo»، وإلّا لا يُمسّ.
- end_date = 2026-12-05 إن كان فارغًا، وإن كان فيه تاريخ يبقى كما هو.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
- تعتمد على 0116.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from datetime import date
from typing import Any

from django.db import migrations

STAMP = "[2026-12-05]"
# البندُ الوحيد: OWN-08، وحالتُه قبل الإغلاق «todo» فقط.
CODE = "OWN-08"
TODO = "todo"
DONE = "done"
PROGRESS_DONE = 100
CLOSE_DATE = date(2026, 12, 5)
# نصُّ سطر الملاحظة بعد الختم، منسوخٌ حرفيًّا من المواصفة.
TEXT = (
    "قرار المالك بصفته مسؤول حماية البيانات (2026-12-05): إخطار ولي الأمر بغياب الطالب إلزامي، "
    "ولا يوقفه سحب الموافقة على الإشعارات الاختيارية. "
    "النص: الدليل التنظيمي لسياسة إدارة سلوك الطلبة 2026، المادة 3.4.1.5 (ص30): "
    "تُخطر إدارة المدرسة يوميًّا وليّ أمر الطالب الغائب في اليوم نفسه هاتفيًّا ونصّيًّا وتوثّق ذلك. "
    "**المقيس (2026-12-05):** notifications/hub.py يعدّ absence من _MANDATORY_SERVICE_EVENTS "
    "فلا يفحص الموافقة، وإشعار الخصوصية templates/parents/consent.html ينصّ على أن إخطارات "
    "الغياب تصل دائمًا. يُغلق بالنصّ والتأكيد المسجَّل (شرط D-04)."
)


def close(item_model: Any) -> list[str]:
    """تُغلق OWN-08 إن كان موجودًا وحالتُه «todo»، وتُلحِق سطرَ الملاحظة مرّةً واحدةً؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=CODE, status=TODO).first()
    if item is None:
        return []
    line = f"{STAMP} {TEXT}"
    item.status = DONE
    item.progress = PROGRESS_DONE
    # إن كان للبند تاريخُ نهايةٍ سابقٌ يبقى كما هو.
    if item.end_date is None:
        item.end_date = CLOSE_DATE
    if line not in item.note:
        item.note = f"{item.note}\n{line}".strip()
    item.save(update_fields=["status", "progress", "end_date", "note", "updated_at"])
    return [CODE]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    close(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0116_sync_rep08_batch5_2026_12_05"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
