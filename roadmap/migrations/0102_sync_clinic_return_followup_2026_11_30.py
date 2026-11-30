"""الخارطة (2026-11-30): تسجيلُ مسار عودة العيادة واستمارات المتابعة (طلب المالك، 2026-11-30).

حارسةٌ على نمط 0101: تُنشأ البنود مرّةً واحدة بالحقول المذكورة، ولا يُلمس بندٌ موجود.
- N-182 مسار عودة الطالب من العيادة: منجز ومنشور، بلا بوابة مالك.
- N-183 محرك استمارات متابعة الأداء: منجز ومنشور، بلا بوابة مالك.
- N-174 يُحدَّث بقرائن آلية إن طابقت حالتُه وتقدُّمه وطلباتُه المتوقَّعةُ بالضبط، وإلا لا يُلمس.
لا تنفيذَ لأيّ بند، ولا يُعدَّل بندٌ قائم غير N-174 بالشرط، ولا يُنشأ غيرُ هذين البندين.
**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

import datetime
from typing import Any

from django.db import migrations

STAMP_NOTE_DAY = "2026-11-30"
DAY_28 = datetime.date(2026, 11, 28)
DAY_29 = datetime.date(2026, 11, 29)
DATE_BASIS = "من تواريخ الدمج؛ سُجّل 2026-11-30"
# ملاحظةُ البندين حرفيًّا كما أمر المالك.
NOTE = f"[{STAMP_NOTE_DAY}] بند جديد. مدموج ومنشور؛ لم يُقَس الاستعمال الفعلي في المدرسة."

# المواصفاتُ الكاملة لكلّ بند جديد؛ الرمزُ صريحٌ كما أمر المالك.
ITEMS: tuple[dict[str, Any], ...] = (
    {
        "code": "N-182",
        "title": "مسار عودة الطالب من العيادة: في الطريق من العيادة وتنبيه المشرف ثم معلم الحصة",
        "start_date": DAY_28,
        "end_date": DAY_28,
        "pr": "#1546 #1547",
        "criterion": (
            "العائد من العيادة يبقى في الطريق حتى يؤكد المشرف أو معلم الحصة وصوله، "
            "وينبَّه المشرف ثم المعلم بعد المهلة."
        ),
        "sort_order": 918,
    },
    {
        "code": "N-183",
        "title": "محرك استمارات متابعة الأداء: الاستمارات الإدارية والأكاديمية",
        "start_date": DAY_28,
        "end_date": DAY_29,
        "pr": "#1550 #1551 #1552",
        "criterion": (
            "استمارات المتابعة الإدارية والأكاديمية تُملأ وتُرسل من محرك واحد "
            "وتظهر في قائمة متابعة الأداء للمخوّل وحده."
        ),
        "sort_order": 919,
    },
)

# تحديثُ بندٍ قائم بحارس: لا يُلمس إلا إن طابق الحالةَ والتقدُّمَ وطلباتِه بالضبط.
UPDATE_CODE = "N-174"
UPDATE_OLD_STATUS = "done"
UPDATE_OLD_PROGRESS = 100
UPDATE_OLD_PR = "#1520 #1521"
UPDATE_NEW_PR = "#1520 #1521 #1549"
UPDATE_NOTE = f"[{STAMP_NOTE_DAY}] أُضيف #1549: قرائن آلية بجانب المؤشرات 1 و2 و3."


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
        status="done",
        progress=100,
        start_date=spec["start_date"],
        end_date=spec["end_date"],
        date_basis=DATE_BASIS,
        effort=2.0,
        deps="",
        criterion=spec["criterion"],
        gate="",
        pr=spec["pr"],
        ref="",
        note=NOTE,
        sort_order=spec["sort_order"],
    )
    return True


def sync(item_model: Any) -> list[str]:
    """تُنشئ البنودَ الجديدة؛ تُرجع رموزَ ما أُنشئ."""
    return [spec["code"] for spec in ITEMS if add_item(item_model, spec)]


def update_n174(item_model: Any) -> bool:
    """تُضيف طلبَ #1549 إلى N-174 إن كان في حالته المتوقَّعة؛ تُرجع True إن تغيّر البند.

    الملاحظةُ تُلحَق مرّةً واحدة فقط، فإعادةُ التشغيل لا تكرّرها.
    """
    item = item_model.objects.filter(
        code=UPDATE_CODE,
        status=UPDATE_OLD_STATUS,
        progress=UPDATE_OLD_PROGRESS,
        pr=UPDATE_OLD_PR,
    ).first()
    if item is None:
        return False
    item.pr = UPDATE_NEW_PR
    if UPDATE_NOTE not in item.note:
        item.note = f"{item.note}\n{UPDATE_NOTE}".strip()
    item.save(update_fields=["pr", "note", "updated_at"])
    return True


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا استيراد (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    sync(item_model)
    update_n174(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0101_sync_monthly_report_2026_11_30"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
