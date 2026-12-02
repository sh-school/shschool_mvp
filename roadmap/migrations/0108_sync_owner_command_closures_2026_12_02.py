"""الخارطة (2026-12-02): إغلاقُ سبعةِ بنودِ أوامرِ إنتاجٍ بإقرار المالك، وبقاءُ N-076 «يجري» بملاحظة.

أمر المالك (2026-12-02): أقرّ أنه شغّل أوامرَ البنودِ الثمانية على الإنتاج، ووافق على إغلاق السبعة.
حارسةٌ على نمط 0106 و0107: تُعدِّل بندًا فقط إن طابقت حالتُه الآن الحالةَ المتوقَّعة.
- السبعةُ (U-01 وU-37 وU-39 وDBT-15 وOWN-29 وOWN-02 وCLN-05): تصير «مُغلَق» (done)،
  والتقدّمُ 100، وتاريخُ النهاية 2026-12-02، وتُلحَق جملةُ الإقرار.
- N-076: يبقى «يجري» (doing) والتقدّمُ كما هو، وتُلحَق جملةُ الملاحظة فقط
  (حذفُ العمود القديم طلبٌ مستقل).
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّرها.
- بندٌ عدّله المطوّرُ فغيّر حالته لا يُلمس، وبندٌ غير موجود يُتخطّى بلا خطأ.
- لا يتغيّر أي حقلٍ آخر، ولا البوّابة، ولا أي بندٍ غير هذه الثمانية.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- لا تنفيذَ لأيّ بند، ولا يُنشأ بندٌ جديد.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

import datetime
from typing import Any

from django.db import migrations

STAMP = "[2026-12-02]"
CLOSE_DAY = datetime.date(2026, 12, 2)
CLOSED_STATUS = "done"
CLOSED_PROGRESS = 100

# كلُّ بندٍ: الرمزُ، والحالةُ المتوقَّعة، وهل يُغلَق (False = يبقى كما هو وتُلحَق الملاحظةُ فقط)، وسطرُ الملاحظة.
ITEMS: tuple[dict[str, Any], ...] = (
    {
        "code": "U-01",
        "expected_status": "todo",
        "close": True,
        "note": f"{STAMP} أُغلق بإقرار المالك أنه شغّل repair_pii_columns على الإنتاج حتى --check.",
    },
    {
        "code": "U-37",
        "expected_status": "todo",
        "close": True,
        "note": f"{STAMP} أُغلق بإقرار المالك أنه شغّل sync_departments --apply --retire-extra على الإنتاج.",
    },
    {
        "code": "U-39",
        "expected_status": "todo",
        "close": True,
        "note": f"{STAMP} أُغلق بإقرار المالك أنه شغّل prune_schedule_archives --apply على الإنتاج.",
    },
    {
        "code": "DBT-15",
        "expected_status": "todo",
        "close": True,
        "note": f"{STAMP} أُغلق بإقرار المالك أنه شغّل migrate_files_to_s3 --apply على الإنتاج.",
    },
    {
        "code": "OWN-29",
        "expected_status": "todo",
        "close": True,
        "note": f"{STAMP} أُغلق بإقرار المالك أنه شغّل scope_principal_admin_access --apply على الإنتاج.",
    },
    {
        "code": "OWN-02",
        "expected_status": "deferred",
        "close": True,
        "note": f"{STAMP} أُغلق بإقرار المالك أنه شغّل seed_quality_templates --apply على الإنتاج.",
    },
    {
        "code": "CLN-05",
        "expected_status": "todo",
        "close": True,
        "note": f"{STAMP} أُغلق بإقرار المالك أنه شغّل تقرير تصنيف حالة التشفير على الإنتاج.",
    },
    {
        "code": "N-076",
        "expected_status": "doing",
        "close": False,
        "note": (f"{STAMP} أقرّ المالك بتشغيل الملء على الإنتاج؛ بقي حذف العمود القديم بطلب مستقل."),
    },
)


def sync_item(item_model: Any, spec: dict[str, Any]) -> bool:
    """تُطبّق التصحيحَ على بندٍ واحد إن طابقت حالتُه المتوقَّعة؛ تُرجع True إن تغيّر.

    إن وُجد سطرُ الملاحظة في البند فقد طُبّق سلفًا فلا يُمسّ، وهذا يمنع التكرار عند إعادة التشغيل.
    """
    item = item_model.objects.filter(
        code=spec["code"],
        status=spec["expected_status"],
    ).first()
    if item is None or spec["note"] in item.note:
        return False
    fields = ["note", "updated_at"]
    if spec["close"]:
        item.status = CLOSED_STATUS
        item.progress = CLOSED_PROGRESS
        item.end_date = CLOSE_DAY
        fields += ["status", "progress", "end_date"]
    item.note = f"{item.note}\n{spec['note']}".strip()
    item.save(update_fields=fields)
    return True


def sync(item_model: Any) -> list[str]:
    """تُطبّق التصحيحاتِ على البنود المطابقة؛ تُرجع رموزَ ما تغيّر."""
    return [spec["code"] for spec in ITEMS if sync_item(item_model, spec)]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    sync(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0107_sync_owner_reconcile_2026_12_02"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
