"""الخارطة (2026-12-16): إغلاق U-12 بعد نشر البطاقات الخمس (هجرة 0132).

أمرُ المالك (2026-12-16): يُغلق بندُ U-12 بعد نشر البطاقات الخمس (#1649 و#1664 و#1665 و#1666 و#1667).

الحارسة: يُعدَّل البندُ إن كان موجودًا وحالتُه ليست «مُغلَق» (done)، وإلّا لا يُمسّ.
- الحالة: done والتقدّم 100؛ وتاريخُ النهاية الموجود يبقى ولو مضى، والفارغ يصير 2026-12-16.
- تاريخُ البداية لا يتغيّر.
- تُضاف #1664 #1665 #1666 #1667 إلى الحقل pr دون تكرار، وإن تجاوز الحقل 64 حرفًا يبقى كما هو.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- لا يتغيّر start_date ولا gate ولا criterion ولا title ولا lane، ولا أي بند آخر.
- العكس: لا شيء (noop)، وقاعدةٌ بلا بنود: لا شيء.
- تعتمد على 0131_u12_note_cleanup_2026_12_14.

**المستودعُ عامّ:** نصوصٌ منسوخةٌ حرفيًّا من المواصفة بلا إضافة.
"""

from datetime import date
from typing import Any

from django.db import migrations

STAMP = "[2026-12-16]"
DONE = "done"
PROGRESS_DONE = 100
CLOSE_DATE = date(2026, 12, 16)

# البندُ الوحيد: U-12، وأرقامُ الطلبات الأربعة الواجب إضافتها إلى pr.
U12 = "U-12"
U12_PRS = "#1664 #1665 #1666 #1667"
# نصُّ سطر الملاحظة بعد الختم، منسوخٌ حرفيًّا من المواصفة.
U12_TEXT = (
    "يُغلق بأمر المالك (2026-12-16) بعد نشر البطاقات الخمس: "
    "#1649 نصوص الأعذار الستة، "
    "و#1664 حقول حادثة الاختبار الخمسة، "
    "و#1665 بيان العذر في سجل الحضور، "
    "و#1666 ملاحظات متابعة الغياب والتواصل والدرجة وسبب الإجازة، "
    "و#1667 عذر الموظف وسبب الإذن ورفض الإجازة وتفاصيل غياب المعلم وتحويل الخروج وملاحظتا الحرمان والغش. "
    "**المقيس (2026-12-16):** سجل ما قبل نشر #1667 طبع 0 صفًّا صريحًا متبقّيًا لكل حقل من الثلاثة والعشرين، "
    "والقراءة من الواجهات كما كانت لأن الحقل المشفَّر يعيد النص عبر الـ ORM. "
    "**استثناءات بقرار المالك:** صفوف سجل التدقيق السابقة على 2026-12-14 تبقى كما هي لأنه سجل لا يُعدَّل؛ "
    "ومستندات الأعذار يكفيها تشفير حاوية التخزين (2026-12-13)؛ "
    "والحقول الإدارية العامّة التي لا تسأل عن سبب صحّي خارج البند، وقائمتها موثّقة خارج المستودع (2026-12-16)."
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


def close_u12(item_model: Any) -> list[str]:
    """تُغلق U-12 إن كان موجودًا وحالتُه ليست «مُغلَق»؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=U12).exclude(status=DONE).first()
    if item is None:
        return []
    item.status = DONE
    item.progress = PROGRESS_DONE
    # تاريخُ النهاية الموجود يبقى ولو كان ماضيًا، والفارغ يُملأ بتاريخ الإغلاق.
    if item.end_date is None:
        item.end_date = CLOSE_DATE
    item.note = _append_note(item.note, U12_TEXT)
    item.pr = _add_pr(item.pr, U12_PRS)
    item.save(update_fields=["status", "progress", "end_date", "note", "pr", "updated_at"])
    return [U12]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    close_u12(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0131_u12_note_cleanup_2026_12_14"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
