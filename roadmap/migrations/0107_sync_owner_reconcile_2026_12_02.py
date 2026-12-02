"""الخارطة (2026-12-02): مطابقةُ خمسةِ بنودٍ ببوّابة المالك بقراره (أمر المالك، 2026-12-02).

حارسةٌ على نمط 0106: تُعدِّل بندًا فقط إن طابقت حالتُه المتوقَّعة (والتقدّمُ إن حُدّد).
- CLN-16: من «قيد الانتظار» (todo) إلى «مؤجَّل» (deferred)، والتقدّم 10.
- REP-08: يبقى «قيد التنفيذ» (doing)، والتقدّم يصير 0 (كان 60).
- REP-09: يبقى «قيد التنفيذ» والتقدّم 15، وتُلحق القراءةُ بالملاحظة.
- REP-22: من «قيد الانتظار» (todo) إلى «قيد التنفيذ» (doing)، والتقدّم 25.
- QCC-10: يبقى «قيد التنفيذ» والتقدّم 50، وتُلحق الملاحظةُ.

- سطرُ الملاحظة يُلحَق مرّةً واحدة فقط: إن وُجد في الملاحظة فالبندُ مطبَّقٌ سلفًا ولا يُمسّ.
- بندٌ عدّله المطوّر من الصفحة (لا يطابق المتوقَّع) لا يُلمس، وبندٌ غير موجود يُتخطّى بلا خطأ.
- لا يتغيّر أي حقلٍ آخر، ولا البوّابة، ولا أي بندٍ غير هذه الخمسة.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- لا تنفيذَ لأيّ بند، ولا يُنشأ بندٌ جديد.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from typing import Any

from django.db import migrations

STAMP = "[2026-12-02]"

# كلُّ بندٍ: الرمزُ، والحالةُ المتوقَّعة، والتقدّمُ المتوقَّع (None = لا يُفحص)، والحالةُ والتقدّمُ الجديدان، وسطرُ الملاحظة.
ITEMS: tuple[dict[str, Any], ...] = (
    {
        "code": "CLN-16",
        "expected_status": "todo",
        "expected_progress": None,
        "status": "deferred",
        "progress": 10,
        "note": (
            f"{STAMP} قرار المالك: مؤجَّل؛ بطاقته W-20261020-039 أُغلقت بـD-524م، "
            "والقائم منه متكرّرو الزيارة (3 فأكثر) والزيارات الأسبوعية في اللوحة (تدقيق 11-26)."
        ),
    },
    {
        "code": "REP-08",
        "expected_status": "doing",
        "expected_progress": 60,
        "status": "doing",
        "progress": 0,
        "note": (
            f"{STAMP} قياس: git for-each-ref refs/heads = 379 فرعًا محليًّا "
            "(324 في 11-26، والمعيار 70 ثم 40)؛ العدد يزيد، فالتقدّم 0% بقرار المالك."
        ),
    },
    {
        "code": "REP-09",
        "expected_status": "doing",
        "expected_progress": 15,
        "status": "doing",
        "progress": 15,
        "note": f"{STAMP} قياس: git worktree list = 108 أشجار (106 في 11-26).",
    },
    {
        "code": "REP-22",
        "expected_status": "todo",
        "expected_progress": None,
        "status": "doing",
        "progress": 25,
        "note": (
            f"{STAMP} قرار المالك: جزئي؛ .github/CODEOWNERS موجود (#1182)، "
            "وصحّة المجتمع في GitHub 50% (المطلوب 85% فأكثر)، "
            "ولا SECURITY.md ولا CONTRIBUTING ولا قوالب بلاغات."
        ),
    },
    {
        "code": "QCC-10",
        "expected_status": "doing",
        "expected_progress": 50,
        "status": "doing",
        "progress": 50,
        "note": (
            f"{STAMP} قرار المالك: 50%؛ المرحلة 1 قائمة "
            "(/command-center/status/ وcollectors/queue.py، #801 و#818)، "
            "والمراحل التالية محجوبة بقرار المالك."
        ),
    },
)


def sync_item(item_model: Any, spec: dict[str, Any]) -> bool:
    """تُطبّق التصحيحَ على بندٍ واحد إن طابق متوقّعه؛ تُرجع True إن تغيّر.

    إن وُجد سطرُ الملاحظة في البند فقد طُبّق سلفًا فلا يُمسّ، وهذا يمنع التكرار عند إعادة التشغيل.
    """
    qs = item_model.objects.filter(code=spec["code"], status=spec["expected_status"])
    if spec["expected_progress"] is not None:
        qs = qs.filter(progress=spec["expected_progress"])
    item = qs.first()
    if item is None or spec["note"] in item.note:
        return False
    item.status = spec["status"]
    item.progress = spec["progress"]
    item.note = f"{item.note}\n{spec['note']}".strip()
    item.save(update_fields=["status", "progress", "note", "updated_at"])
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
        ("roadmap", "0106_sync_owner_closures_2026_12_01"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
