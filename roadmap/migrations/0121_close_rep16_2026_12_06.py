"""الخارطة (2026-12-06): إغلاق REP-16 بقرار المالك، دون تغيير أي بند آخر (هجرة 0121).

أمرُ المالك (2026-12-06): REP-16 «يبقى قراري، ويُغلق البند».

الحقول المحدّثة: status وprogress وend_date وnote وpr وupdated_at.
end_date يبقى إن كان فيه تاريخ، وإلّا يصير تاريخ الإغلاق.
pr: يُضاف الرقم #1596 إن لم يكن فيه، دون تكرار، وإن تجاوز الحقل 64 حرفًا يبقى كما هو.
لا يتغيّر start_date ولا gate ولا criterion ولا title ولا lane، ولا أي بند آخر.

الحارسةُ: يُعدَّل البندُ إن كان موجودًا وحالتُه ليست «مُغلَق» (done)، وإلّا لا يُمسّ.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
- تعتمد على 0120.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from datetime import date
from typing import Any

from django.db import migrations

STAMP = "[2026-12-06]"
DONE = "done"
PROGRESS_DONE = 100
CLOSE_DATE = date(2026, 12, 6)

# REP-16: يُغلق، ويُضاف إلى الحقل pr الرقمُ #1596 إن كان ناقصًا.
REP16 = "REP-16"
REP16_PR = "#1596"
# نصُّ سطر الملاحظة بعد الختم، منسوخٌ حرفيًّا من المواصفة.
REP16_TEXT = (
    "يُغلق بقرار المالك (2026-12-06) باختياره «يبقى قراري، ويُغلق البند»: "
    "وسم «نشر-عاجل» يبقى قرار المالك ولا يُقصر على الإصلاحات بالشيفرة (الوسم يُضاف بحساب المالك)، "
    "ويُقاس استعماله بأداة urgent_ratio.py في المشغّل. "
    "**المقيس (2026-12-06):** RK7 = 0 في أسبوعين متتاليين (2026-11-22 إلى 2026-12-05): "
    "105 نشرات على الإنتاج، منها 4 نجحت داخل نافذة الدوام بوقت حالة النجاح في deployments، "
    "وكلها موسومة «نشر-عاجل» (#1499 و#1520 و#1581 و#1590)، وكلها ميزات أو وثائق لا إصلاحات. "
    "الحالات الثلاث: الوسم المتأخّر مختبَر في tests/test_deploy_safety_guards.py، "
    "وفرق وقت الفحص والدمج يغطّيه منع الطابور من 06:00 (#1596)، "
    "والمجموعة بلا وسم يغطّيها إعداد الطابور max_entries_to_merge = 1 (مقيس 2026-12-04) لا اختبار."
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


def close_rep16(item_model: Any) -> list[str]:
    """تُغلق REP-16 إن كان موجودًا وحالتُه ليست «مُغلَق»؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=REP16).exclude(status=DONE).first()
    if item is None:
        return []
    item.status = DONE
    item.progress = PROGRESS_DONE
    # إن كان للبند تاريخُ نهايةٍ سابقٌ يبقى كما هو.
    if item.end_date is None:
        item.end_date = CLOSE_DATE
    item.note = _append_note(item.note, REP16_TEXT)
    item.pr = _add_pr(item.pr, REP16_PR)
    item.save(update_fields=["status", "progress", "end_date", "note", "pr", "updated_at"])
    return [REP16]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    close_rep16(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0120_close_rep08_note_rep09_2026_12_05"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
