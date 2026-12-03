"""الخارطة (2026-12-03): ملاحظاتُ N-183 وN-176 وWNG-01 بعد طلبات اليوم (طلب المالك 2026-12-03).

أمرُ المالك: تُسجَّل في البنود الثلاثة المغلقة ملاحظةٌ لكلٍّ بما اندمج ونُشر، وتُضاف أرقامُ الطلبات إلى الحقل pr
إن لم تكن فيه (على نمط _add_pr في 0093). لا تُغيَّر الحالةُ ولا التقدّمُ ولا التواريخ ولا البوّابةُ ولا أيُّ بندٍ آخر.
الحقول المحدّثة: note وpr وupdated_at.

حارسةٌ على نمط 0110: يُعدَّل البندُ إن كانت حالتُه «مُغلَق» (done) وتقدّمُه 100، وإلّا لا يُمسّ.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from typing import Any

from django.db import migrations

STAMP = "[2026-12-03]"
# البنودُ الثلاثة وأرقامُ طلباتها الواجب إضافتُها إلى pr، وسطرُ ملاحظةِ كلٍّ منها.
ITEMS: tuple[tuple[str, str, str], ...] = (
    (
        "N-183",
        "#1590",
        "#1590: قسم «القيادة العليا» في استمارتي متابعة النائبين (28 و41) يملؤه المدير وحده. "
        "**المقيس (2026-12-03):** الطلب مدموج ومنشور، وتُحقِّق منه على الإنتاج عند الإيداع 49ff9a1. "
        "**لم يُقَس** الاستعمال الفعلي في المدرسة. لا تغيّر في الحالة أو التقدّم.",
    ),
    (
        "N-176",
        "#1590 #1591",
        "#1590: رابطا «القيادة العليا» في التبويب وحذف بند «الأقسام الإدارية» من الكادر الإداري، "
        "ثم #1591: حذفه من الصف الأخير. **المقيس (2026-12-03):** الطلبان مدموجان ومنشوران. "
        "**لم يُقَس** الاستعمال الفعلي في المدرسة. لا تغيّر في الحالة أو التقدّم.",
    ),
    (
        "WNG-01",
        "#1580 #1589 #1592",
        "اكتمل تقليص حقل المشرف القديم على الجناح: #1580 حوّل كل قراءة له إلى سجلّ التعيين الزمني، "
        "ثم #1589 أزاله من الكود و#1592 حذف عموده من القاعدة؛ فعبارة ملاحظة 2026-11-19 عن بقاء "
        "الحقل القديم لم تعد قائمة. **المقيس (2026-12-03):** الطلبات مدموجة، ونقطة الصحة على الإنتاج "
        "تُظهر الإيداع 2bec16e. **لم يُقَس** الاستعمال الفعلي في المدرسة. لا تغيّر في الحالة أو التقدّم.",
    ),
)
# البندُ يُعدَّل فقط إن كانت حالتُه وتقدّمُه هذان (أغلقته الهجراتُ السابقة).
EXPECTED_STATUS = "done"
EXPECTED_PROGRESS = 100


def _add_pr(existing: str, token: str) -> str:
    """تُضيف أرقامَ الطلبات دون تكرارٍ ودون تجاوز حدّ الحقل 64 (وإلّا يبقى الحقلُ كما هو)."""
    joined = " ".join(dict.fromkeys([*existing.split(), *token.split()]))
    return joined if len(joined) <= 64 else existing


def sync(item_model: Any) -> list[str]:
    """تُلحِق سطرَ الملاحظة وأرقامَ الطلبات بكلّ بندٍ «مُغلَق» بتقدّم 100؛ تُرجع رموزَ ما تغيّر."""
    changed: list[str] = []
    for code, prs, text in ITEMS:
        item = item_model.objects.filter(
            code=code, status=EXPECTED_STATUS, progress=EXPECTED_PROGRESS
        ).first()
        if item is None:
            continue
        line = f"{STAMP} {text}"
        new_note = item.note if line in item.note else f"{item.note}\n{line}".strip()
        new_pr = _add_pr(item.pr, prs)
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
        ("roadmap", "0110_sync_cln05_report_note_2026_12_02"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
