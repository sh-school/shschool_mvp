"""الخارطة (2026-11-30): تسجيلُ مسار التقرير الشهري وروابط أولياء الأمور (طلب المالك، 2026-11-30).

حارسةٌ على نمط 0092: تُنشأ البنود مرّةً واحدة بالحقول المذكورة، ولا يُلمس بندٌ موجود.
- N-180 روابط تقارير الأداء الشهرية لأولياء الأمور: منجز ومنشور، بلا بوابة مالك.
- N-181 دورة التقرير الشهري: قيد التنفيذ حتى أول دورة حقيقية على الإنتاج، بلا بوابة مالك.
لا تنفيذَ لأيّ بند، ولا يُعدَّل بندٌ قائم، ولا يُنشأ غيرُ هذين البندين.
**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

import datetime
from typing import Any

from django.db import migrations

STAMP_NOTE_DAY = "2026-11-30"
START_DAY = datetime.date(2026, 11, 29)
DATE_BASIS = "من تواريخ الدمج؛ سُجّل 2026-11-30"

# المواصفاتُ الكاملة لكلّ بند؛ الرمزُ صريحٌ كما أمر المالك.
ITEMS: tuple[dict[str, Any], ...] = (
    {
        "code": "N-180",
        "title": "روابط تقارير الأداء الشهرية لأولياء الأمور وتصديرها إلى Excel",
        "status": "done",
        "progress": 100,
        "end_date": START_DAY,
        "pr": "#1553 #1554",
        "criterion": "لكل طالب رابط خاص يفتح تقريره مباشرة، وملف Excel بالروابط للمخوّل وحده.",
        "note": (
            f"[{STAMP_NOTE_DAY}] بند جديد. منشور ومستعمل على الإنتاج: "
            "رُفعت دفعة تقارير وأُرسلت روابطها."
        ),
        "sort_order": 916,
    },
    {
        "code": "N-181",
        "title": "التقرير الشهري لأداء الطلبة: دورة الرصد والاعتماد وتوليد PDF ولوحات الإنجاز",
        "status": "doing",
        "progress": 80,
        "end_date": None,
        "pr": "#1555 #1556 #1557 #1564",
        "criterion": "دورة شهرية كاملة على الإنتاج: رصد المعلمين ثم اعتماد المسؤول ثم توليد التقارير والروابط.",
        "note": (
            f"[{STAMP_NOTE_DAY}] بند جديد. الشيفرة مدموجة ومنشورة؛ "
            "يُغلق بعد أول دورة حقيقية على الإنتاج."
        ),
        "sort_order": 917,
    },
)


def add_item(item_model: Any, spec: dict[str, Any]) -> bool:
    """تُنشئ بندَ المواصفة مرّةً واحدة؛ تُرجع True إن أُنشئ.

    تتخطّى صامتةً إن وُجد الرمزُ في القاعدة، أو حمل بندٌ قائمٌ أحدَ أرقام طلباتِه.
    """
    if item_model.objects.filter(code=spec["code"]).exists():
        return False
    if any(item_model.objects.filter(pr__contains=token).exists() for token in spec["pr"].split()):
        return False
    item_model.objects.create(
        code=spec["code"],
        src="N",
        lane="product",
        title=spec["title"],
        status=spec["status"],
        progress=spec["progress"],
        start_date=START_DAY,
        end_date=spec["end_date"],
        date_basis=DATE_BASIS,
        effort=2.0,
        deps="",
        criterion=spec["criterion"],
        gate="",
        pr=spec["pr"],
        ref="",
        note=spec["note"],
        sort_order=spec["sort_order"],
    )
    return True


def sync(item_model: Any) -> list[str]:
    """تُنشئ البنودَ الجديدة؛ تُرجع رموزَ ما أُنشئ."""
    return [spec["code"] for spec in ITEMS if add_item(item_model, spec)]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا استيراد (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    sync(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0100_sync_u11_done_2026_11_28"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
