"""الخارطة (2026-11-30): سدُّ فجوة المزامنة، وما دُمج ولم يُسجَّل بعد (أمر المالك، 2026-11-30).

حارسةٌ على نمط 0101 و0100، ولا تُعدّل إلا ما طابق حالتَه المتوقَّعةَ بالضبط:
- U-11: تخطّتْه 0096 و0100 على الإنتاج لأن تقدّمه 0 لا 10، فيُغلق هنا إن كان «مُفرَّغًا» (todo وتقدّم 0).
- N-181 وR-5: تُضاف إلى حقل الطلبات أرقامُ ما دُمج بعدهما، ولا يتغيّر شيءٌ غيرُ الحقل.
- N-184 وN-185: بندان جديدان لطلبات مدموجة ومنشورة، يُنشآن مرّةً واحدة فقط.

تفصيلُ الحارس:
- الرمزُ الموجود مسبقًا لا يُلمس، ومن ذلك أن إعادةَ التشغيل لا تكرّر البنود.
- لا يُفحص حقلُ الطلبات لمنع إنشاء البند: طلباتٌ مثل #1483 و#1490 مذكورةٌ في بندٍ آخر (N-155)
  ولا يجوز أن تُسقط البند الجديد.
- قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة) تعود فورًا دون أيّ تغيير.

لا تنفيذَ لأيّ بند، ولا بوابةَ مالك على البنود الجديدة، ولا تغييرَ لأيّ بند آخر.
**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

import datetime
from typing import Any

from django.db import migrations

STAMP = "[2026-11-30]"
DATE_BASIS = "من تواريخ الدمج؛ سُجّل 2026-11-30"

# ── U-11: إغلاقُ البند بعد نشر المرحلة 2 ──
U11_CODE = "U-11"
U11_OLD_STATUS = "todo"
U11_OLD_PROGRESS = 0
U11_NEW_STATUS = "done"
U11_NEW_PROGRESS = 100
U11_END = datetime.date(2026, 11, 28)
U11_PRS = "#1527 #1541 #1544"
U11_NOTE = (
    "منجز ومنشور: المحو يجهّل السجل الأكاديمي ولا يحذفه، "
    "ولا ينفَّذ إلا بتوقيعين أحدهما لمسؤول حماية البيانات."
)
# علامةُ الملاحظة: إن وُجدت فلا تُلحَق مرّةً أخرى.
U11_MARK = "منجز ومنشور: المحو يجهّل"

# ── تحديثُ حقل الطلبات فقط عند المطابقة التامّة ──
PR_UPDATES: tuple[dict[str, str], ...] = (
    {"code": "N-181", "old": "#1555 #1556 #1557 #1564", "new": "#1555 #1556 #1557 #1564 #1563"},
    {"code": "R-5", "old": "#504", "new": "#504 #1489"},
)

# ── بندان جديدان لطلبات مدموجة ومنشورة (منجز، تقدّم 100، بلا بوابة مالك) ──
NEW_ITEMS: tuple[dict[str, Any], ...] = (
    {
        "code": "N-184",
        "lane": "quality",
        "title": "صيانة CI والأدوات: الحراس المحليون وDependabot وترقية playwright",
        "start": datetime.date(2026, 11, 19),
        "end": datetime.date(2026, 11, 20),
        "pr": "#1462 #1467 #1468 #1471 #1472 #1473 #1474 #1476 #1483 #1490",
        "criterion": "الطلبات المذكورة مدموجة وCI أخضر.",
        "sort_order": 920,
    },
    {
        "code": "N-185",
        "lane": "frontend",
        "title": "إصلاحات صغيرة: ختم أيقونة المنصة وحارس الروابط وإعدادات الإشعارات",
        "start": datetime.date(2026, 11, 26),
        "end": datetime.date(2026, 11, 28),
        "pr": "#1524 #1542 #1548",
        "criterion": "الطلبات المذكورة مدموجة ومنشورة.",
        "sort_order": 921,
    },
)
NEW_NOTE = f"{STAMP} بند جديد لتسجيل طلبات مدموجة."


def sync_u11(item_model: Any) -> bool:
    """تُغلق U-11 إن كان «مُفرَّغًا» (todo وتقدّم 0)؛ تُرجع True إن تغيّر البند."""
    item = item_model.objects.filter(
        code=U11_CODE, status=U11_OLD_STATUS, progress=U11_OLD_PROGRESS
    ).first()
    if item is None or U11_MARK in item.note:
        return False
    item.status = U11_NEW_STATUS
    item.progress = U11_NEW_PROGRESS
    item.end_date = U11_END
    item.pr = U11_PRS
    item.note = f"{item.note}\n{STAMP} {U11_NOTE}".strip()
    item.save(update_fields=["status", "progress", "end_date", "pr", "note", "updated_at"])
    return True


def sync_pr(item_model: Any, spec: dict[str, str]) -> bool:
    """تُحدّث حقلَ الطلبات إن طابق القيمةَ القديمةَ بالضبط؛ تُرجع True إن تغيّر البند."""
    item = item_model.objects.filter(code=spec["code"], pr=spec["old"]).first()
    if item is None:
        return False
    item.pr = spec["new"]
    item.save(update_fields=["pr", "updated_at"])
    return True


def add_new_item(item_model: Any, spec: dict[str, Any]) -> bool:
    """تُنشئ بندَ المواصفة مرّةً واحدة؛ تُرجع True إن أُنشئ.

    الحارسُ على الرمز وحده: رقمُ طلبٍ مذكورٌ في بندٍ آخر لا يمنع الإنشاء.
    """
    if item_model.objects.filter(code=spec["code"]).exists():
        return False
    item_model.objects.create(
        code=spec["code"],
        src="N",
        lane=spec["lane"],
        title=spec["title"],
        status="done",
        progress=100,
        start_date=spec["start"],
        end_date=spec["end"],
        date_basis=DATE_BASIS,
        effort=2.0,
        deps="",
        criterion=spec["criterion"],
        gate="",
        pr=spec["pr"],
        ref="",
        note=NEW_NOTE,
        sort_order=spec["sort_order"],
    )
    return True


def sync(item_model: Any) -> list[str]:
    """تُطبّق كلَّ التغييرات؛ تُرجع رموزَ ما تغيّر أو أُنشئ."""
    changed: list[str] = []
    if sync_u11(item_model):
        changed.append(U11_CODE)
    for spec in PR_UPDATES:
        if sync_pr(item_model, spec):
            changed.append(spec["code"])
    for spec in NEW_ITEMS:
        if add_new_item(item_model, spec):
            changed.append(spec["code"])
    return changed


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    sync(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0104_sync_owner_closures_2026_11_30"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
