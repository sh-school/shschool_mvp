"""الخارطة (2026-11-30): تصحيحُ نسب تقدّم بنود العيادة وفق تدقيق 2026-11-26 (طلب المالك، 2026-11-30).

حارسةٌ على نمط 0102: تحدّث بنداً فقط إن طابقت حالتُه «قيد التنفيذ» وتقدّمُه صفرًا بالضبط.
- التقدّم يصير الرقمَ المذكور، والحالةُ تبقى كما هي.
- تُلحَق بالملاحظة جملةُ التقدير مرّةً واحدة فقط.
- إن خالف البندُ المتوقَّعَ فلا يُلمس، وكذلك أيُّ بندٍ آخر.
لا تنفيذَ لأيّ بند، ولا يُنشأ بندٌ جديد.
**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from typing import Any

from django.db import migrations

AUDIT_DAY = "2026-11-26"
STAMP_NOTE_DAY = "2026-11-30"
# علامةُ الملاحظة: إن وُجدت في الملاحظة فلا تُلحَق مرّةً أخرى.
NOTE_MARK = f"تقدير التقدم من تدقيق {AUDIT_DAY}"
EXPECTED_STATUS = "doing"
EXPECTED_PROGRESS = 0

# المواصفاتُ: الرمزُ، والتقدّمُ الجديد، وما تبقّى كما أمر المالك حرفيًّا.
ITEMS: tuple[dict[str, Any], ...] = (
    {
        "code": "CLN-00",
        "progress": 75,
        "rest": "إغلاق البنود الفرعية المفتوحة وقياس زمن التسجيل.",
    },
    {
        "code": "CLN-02",
        "progress": 90,
        "rest": "عدّ السجلات القديمة على الإنتاج بقرار المالك.",
    },
    {
        "code": "CLN-07",
        "progress": 80,
        "rest": "قياس زمن التسجيل على الإنتاج وفحص الوصولية.",
    },
    {
        "code": "CLN-09",
        "progress": 80,
        "rest": "زر يطلق التصدير الشهري.",
    },
    {
        "code": "CLN-12",
        "progress": 60,
        "rest": "المؤشرات بقيمها في الخارطة ورابط للصفحة وقياس الإنتاج.",
    },
    {
        "code": "CLN-13",
        "progress": 60,
        "rest": "شاشة الصرف وتسجيل الموافقة واعتماد القائمة.",
    },
    {
        "code": "CLN-14",
        "progress": 70,
        "rest": "زر يطلق PDF الشهري ومطابقة المجاميع.",
    },
    {
        "code": "CLN-17",
        "progress": 90,
        "rest": "وصول التنبيه إلى الإدارة.",
    },
    {
        "code": "CLN-19",
        "progress": 60,
        "rest": "شاشة للتسجيل وتنبيه الإدارة وتسجيل العودة.",
    },
)


def note_for(rest: str) -> str:
    """تُرجع جملة التقدير المرسومة لبندٍ بقيّةِ عملِه."""
    return f"[{STAMP_NOTE_DAY}] {NOTE_MARK}. الباقي: {rest}"


def update_item(item_model: Any, spec: dict[str, Any]) -> bool:
    """تُحدّث تقدّم بندٍ واحدٍ إن طابق متوقّعه؛ تُرجع True إن تغيّر.

    الملاحظةُ تُلحَق مرّةً واحدة فقط، فإعادةُ التشغيل لا تكرّرها.
    """
    item = item_model.objects.filter(
        code=spec["code"],
        status=EXPECTED_STATUS,
        progress=EXPECTED_PROGRESS,
    ).first()
    if item is None:
        return False
    item.progress = spec["progress"]
    if NOTE_MARK not in item.note:
        item.note = f"{item.note}\n{note_for(spec['rest'])}".strip()
    item.save(update_fields=["progress", "note", "updated_at"])
    return True


def sync(item_model: Any) -> list[str]:
    """تُحدّث البنودَ المطابقة؛ تُرجع رموزَ ما تغيّر."""
    return [spec["code"] for spec in ITEMS if update_item(item_model, spec)]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    sync(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0102_sync_clinic_return_followup_2026_11_30"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
