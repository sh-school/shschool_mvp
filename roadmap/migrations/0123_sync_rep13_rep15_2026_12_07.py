"""الخارطة (2026-12-07): REP-13 قيد التنفيذ وتصحيح ملاحظة REP-15، دون إغلاق أيّ بند (هجرة 0123).

أمرُ المالك (2026-12-07): «طلب الآن بقيد التنفيذ».

REP-13: تصير حالتُه doing إن كانت todo، وإلّا تبقى كما هي؛ ويُلحَق سطرُ الملاحظة مرّةً واحدةً.
REP-15: تبقى حالتُه كما هي؛ ويُلحَق سطرُ التصحيح مرّةً واحدةً.

الحقول المحدّثة: status وnote وupdated_at وحدها (لـREP-15 بلا status).
لا يتغيّر progress ولا start_date ولا end_date ولا date_basis ولا gate ولا criterion
ولا title ولا lane ولا pr ولا أي بند آخر.

الحارسةُ: يُعدَّل البندُ إن كان موجودًا وحالتُه ليست «مُغلَق» (done)، وإلّا لا يُمسّ.
- قاعدةٌ بلا بنود: لا شيء يُزامَن.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- تعتمد على 0122.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from typing import Any

from django.db import migrations

STAMP = "[2026-12-07]"
TODO = "todo"
DOING = "doing"
DONE = "done"

# REP-13: يصير doing إن كان todo، ويُلحَق سطرُ الملاحظة مرّةً واحدةً.
REP13 = "REP-13"
REP13_TEXT = (
    "أُعيدت كتابة تاريخ المستودع ودُفعت بقرار المالك بعد بروفتين ناجحتين على مرآة معزولة. "
    "**المقيس (2026-12-07):** على نسخة جديدة من origin: RK4 = 0، وجذر واحد بلا شجرة يتيمة، "
    "وحماية main وقواعدها عادت مطابقة للّقطة السابقة بالـAPI. "
    "**باقٍ:** متابعة ما لا تمسّه الكتابة مع دعم GitHub، ثم التحقّق منه والإغلاق."
)

# REP-15: تبقى حالتُه كما هي، ويُلحَق سطرُ التصحيح مرّةً واحدةً.
REP15 = "REP-15"
REP15_TEXT = (
    "تصحيح لسطر 2026-12-07 (#1619): عبارة «وأكّد المالك فكّها على جهازه» لم تكن دقيقة؛ "
    "فكّ النسخة على جهاز المالك لم يُجرَ بعد، وهو شرط قبل حذف سرّ النسخ الباقي من المستودع. "
    "بقية السطر كما هي."
)


def _append_note(note: str, text: str) -> str:
    """تُلحِق سطرَ الملاحظة بعد الختم مرّةً واحدةً فقط، ولا تُلحقه إن كان النصّ نفسه موجودًا."""
    if text in note:
        return note
    return f"{note}\n{STAMP} {text}".strip()


def _sync_one(item_model: Any, code: str, text: str, promote_todo: bool) -> list[str]:
    """تُحدّث بندًا إن كان موجودًا وحالتُه ليست «مُغلَق»؛ تُرجع رمزه إن تغيّر شيء.

    لا تُحفظ الصفوف إلّا إن تغيّر شيء، فإعادةُ التشغيل لا تُحدِث أيَّ كتابة.
    """
    item = item_model.objects.filter(code=code).exclude(status=DONE).first()
    if item is None:
        return []
    before = (item.status, item.note)
    # todo تصير doing عند الطلب، وغيرها يبقى كما هو.
    if promote_todo and item.status == TODO:
        item.status = DOING
    item.note = _append_note(item.note, text)
    if (item.status, item.note) == before:
        return []
    item.save(update_fields=["status", "note", "updated_at"])
    return [code]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    _sync_one(item_model, REP13, REP13_TEXT, promote_todo=True)
    _sync_one(item_model, REP15, REP15_TEXT, promote_todo=False)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0122_sync_rep15_2026_12_07"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
