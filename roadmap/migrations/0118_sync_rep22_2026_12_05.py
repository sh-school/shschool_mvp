"""الخارطة (2026-12-05): ملاحظة REP-22 بعد #1606 ونسبة صحّة المجتمع، بلا إغلاق (هجرة 0118).

أمرُ المالك (2026-12-05): تُسجَّل في البند REP-22 ملاحظةٌ واحدةٌ بلا إغلاق، ويُضاف #1606 إلى الحقل pr إن لم يكن فيه.
لا يُغلق البند لأن معياره فيه أجزاءٌ باقية غير نسبة صحّة المجتمع.
لا تُغيَّر الحالةُ ولا التقدّمُ ولا التواريخُ ولا البوّابةُ ولا المعيارُ.
الحقول المحدّثة: note وpr وupdated_at فقط.

الحارسةُ: يُعدَّل البندُ إن كان موجودًا وحالتُه ليست «مُغلَق» (done)، وإلّا لا يُمسّ.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
- تعتمد على 0117، ولا تمسّ أيَّ بندٍ آخر.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from typing import Any

from django.db import migrations

STAMP = "[2026-12-05]"
# حالةُ البند المُغلَق: البندُ بهذه الحالة لا يُمسّ.
DONE = "done"
# البندُ الوحيد: REP-22، وطلبُه الواجب إضافتُه إلى pr، وسطرُ ملاحظتِه بعد الختم.
ITEMS: tuple[tuple[str, str, str], ...] = (
    (
        "REP-22",
        "#1606",
        "#1606: مدوّنة السلوك CODE_OF_CONDUCT.md وإحالة CONTRIBUTING إليها مع اختبار. "
        "**المقيس (2026-12-05):** صحّة المجتمع في GitHub = 87% (كانت 75%، والمعيار 85% فأكثر) "
        "من community/profile. "
        "**باقٍ:** CODEOWNERS لا يغطّي scripts/deploy_window.py (طلبه مُرسَل)، "
        "ورابط documentation يشير إلى الفرع master، وحسم بروتوكول «اعتماد ثلاثة أقسام»، "
        "وشرط المراجعة الثانية أو حارس الاختبار بوسم لطلب يعدّل بوّابة. "
        "لا تغيّر في الحالة أو التقدّم.",
    ),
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


def sync(item_model: Any) -> list[str]:
    """تُلحِق سطرَ الملاحظة ورقمَ الطلب بالبند REP-22 إن كان موجودًا وحالتُه ليست «مُغلَق»؛ تُرجع رموزَ ما تغيّر."""
    changed: list[str] = []
    for code, pr, text in ITEMS:
        item = item_model.objects.filter(code=code).exclude(status=DONE).first()
        if item is None:
            continue
        line = f"{STAMP} {text}"
        new_note = item.note if line in item.note else f"{item.note}\n{line}".strip()
        new_pr = _add_pr(item.pr, pr)
        if new_note == item.note and new_pr == item.pr:
            continue
        item.note = new_note
        item.pr = new_pr
        item.save(update_fields=["note", "pr", "updated_at"])
        changed.append(code)
    return changed


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    sync(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0117_close_own08_2026_12_05"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
