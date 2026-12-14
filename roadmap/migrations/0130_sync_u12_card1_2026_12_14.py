"""الخارطة (2026-12-14): تقدّم U-12 بعد نشر البطاقة 1 من 3 دون إغلاق (هجرة 0130).

أمرُ المالك (2026-12-14): تحديثُ بند U-12 بعد نشر البطاقة الأولى (الطلب #1649). البندُ لا يُغلق.

الحارسة: يُعدَّل البندُ إن كان موجودًا وحالتُه ليست «مُغلَق» (done)، وإلّا لا يُمسّ.
- الحالة: doing، والتقدّم 33 (بطاقةٌ من ثلاث)؛ وإن كان التقدّمُ الموجود أكبرَ يبقى.
- تاريخُ البداية الموجود يبقى، والفارغ يصير 2026-12-14. تاريخُ النهاية لا يتغيّر.
- يُضاف #1649 إلى الحقل pr دون تكرار، وإن تجاوز الحقل 64 حرفًا يبقى كما هو.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- لا يتغيّر end_date ولا gate ولا criterion ولا title ولا lane، ولا أي بند آخر.
- العكس: لا شيء (noop)، وقاعدةٌ بلا بنود: لا شيء يُزامَن.
- تعتمد على 0129_close_rep09_2026_12_13.

**المستودعُ عامّ:** نصوصٌ منسوخةٌ حرفيًّا من المواصفة بلا إضافة.
"""

from datetime import date
from typing import Any

from django.db import migrations

STAMP = "[2026-12-14]"
DONE = "done"
DOING = "doing"
PROGRESS_CARD1 = 33
START_DATE = date(2026, 12, 14)

# البندُ الوحيد: U-12، ورقمُ الطلب الواجب إضافته إلى pr.
U12 = "U-12"
U12_PR = "#1649"
# نصُّ سطر الملاحظة بعد الختم، منسوخٌ حرفيًّا من المواصفة.
U12_TEXT = (
    "البطاقة 1 من 3 دُمجت (#1649) ونُشرت في 2026-12-14: "
    "شُفّرت نصوص الأعذار الستة في operations بالحقل المشفَّر "
    "(بيان عذر الغياب وسبب القبول بعد المهلة وسبب الرفض، وبيان عذر التأخّر، وسبب الخروج المعذور، وتفصيل إذن الخروج)، "
    "وسجل التدقيق يكتب من الآن علامة وجود السبب لا نصّه. "
    "**المقيس (2026-12-14):** الهجرة operations.0105 طُبّقت على الإنتاج، "
    "وأمر encrypt_excuse_texts --apply في سجل ما قبل النشر طبع 0 صفًّا صريحًا لكل حقل من الستة. "
    "**باقٍ:** البطاقة 2 (حقول إصابات الاختبارات، بعد اختبارات الفصل الأول) "
    "والبطاقة 3 (ملاحظات العذر في سجل الحضور)؛ "
    "ومستندات الأعذار يكفيها تشفير حاوية التخزين بقرار المالك (2026-12-13). "
    "لا يُغلق البند قبل البطاقتين وقبل قرار المالك في نقطتين موثّقتين خارج المستودع."
)


def _add_pr(existing: str, token: str) -> str:
    """تُضيف أرقامَ الطلبات الناقصةَ فقط دون تكرار، ودون تجاوز حدّ الحقل 64 (وإلّا يبقى الحقلُ كما هو)."""
    if not token:
        return existing
    present = existing.split()
    missing = [part for part in token.split() if part not in present]
    if not missing:
        return existing
    joined = " ".join([*present, *missing])
    return joined if len(joined) <= 64 else existing


def _append_note(note: str, text: str) -> str:
    """تُلحِق سطرَ الملاحظة بعد الختم مرّةً واحدةً فقط؛ إعادةُ التشغيل لا تكرّره."""
    line = f"{STAMP} {text}"
    return note if line in note else f"{note}\n{line}".strip()


def sync_u12(item_model: Any) -> list[str]:
    """تُحدّث U-12 إن كان موجودًا وحالتُه ليست «مُغلَق»؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=U12).exclude(status=DONE).first()
    if item is None:
        return []
    before = (item.status, item.progress, item.start_date, item.note, item.pr)
    item.status = DOING
    # التقدّم الأكبر الموجود يبقى، والأصغر يُرفع إلى بطاقة واحدة من ثلاث.
    item.progress = max(item.progress, PROGRESS_CARD1)
    # إن كان للبند تاريخُ بداية يبقى كما هو.
    if item.start_date is None:
        item.start_date = START_DATE
    item.note = _append_note(item.note, U12_TEXT)
    item.pr = _add_pr(item.pr, U12_PR)
    # إعادةُ التشغيل لا تُغيّر شيئًا: لا حفظ ولا إبلاغ بتغيّر.
    if before == (item.status, item.progress, item.start_date, item.note, item.pr):
        return []
    item.save(update_fields=["status", "progress", "start_date", "note", "pr", "updated_at"])
    return [U12]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    sync_u12(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0129_close_rep09_2026_12_13"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
