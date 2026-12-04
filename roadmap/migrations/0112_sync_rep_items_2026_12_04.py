"""الخارطة (2026-12-04): ملاحظاتُ REP-14 وREP-15 وREP-16 وREP-22 وREP-08 بعد طلبات اليوم (طلب المالك 2026-12-04).

أمرُ المالك: تُسجَّل في البنود الخمسة ملاحظةٌ لكلٍّ بما اندمج أو أُنجز، وتُضاف أرقامُ الطلبات إلى الحقل pr
إن لم تكن فيه (على نمط _add_pr في 0093). لا يُغلق أيٌّ منها: لكلٍّ أجزاءٌ باقية.
الحقول المحدّثة: note وpr وupdated_at.

الحارسةُ: يُعدَّل البندُ إن كان موجودًا وحالتُه ليست «مُغلَق» (done)، وإلّا لا يُمسّ.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- البندُ الذي لا طلبَ له (REP-14 وREP-08) لا يُمسّ حقلُ pr فيه.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from typing import Any

from django.db import migrations

STAMP = "[2026-12-04]"
# حالةُ البند المُغلَق: البندُ بهذه الحالة لا يُمسّ.
DONE = "done"
# البنودُ الخمسة بترتيب المواصفة، وأرقامُ طلباتها الواجب إضافتُها إلى pr (فارغٌ: لا طلبَ لها)، وسطرُ ملاحظةِ كلٍّ منها.
ITEMS: tuple[tuple[str, str, str], ...] = (
    (
        "REP-14",
        "",
        "أُنجز جزء بإعداد المستودع في GitHub بلا طلب: دمج rebase معطّل، وحُذفت القاعدتان المعطّلتان. "
        "**المقيس (2026-12-04):** allow_rebase_merge = false، والقاعدة النشطة الوحيدة merge-queue-main. "
        "**باقٍ:** قاعدة الوسوم التي تمنع حذف archive/* وتحريكه، وتوحيد وسوم archive. "
        "لا تغيّر في الحالة أو التقدّم.",
    ),
    (
        "REP-15",
        "#1595",
        "#1595: وظيفتا النسخ وتمرين الاستعادة تعملان داخل البيئة المحميّة backup المقصورة على main، "
        "والاستعادة لا تطبع محتوى القاعدة، مع اختبارات ووثيقة خطوات المالك. "
        "**المقيس (2026-12-04):** الطلب مدموج، وسياسة فروع البيئة backup هي main وحدها. "
        "**باقٍ بيد المالك:** دور القراءة فقط، ونقل الأسرار إلى البيئة، وتمرين الاستعادة اليدوي. "
        "لا تغيّر في الحالة أو التقدّم.",
    ),
    (
        "REP-16",
        "#1596",
        "#1596: طابور الدمج يمتنع من 06:00 أيام الدوام (هامش ساعة قبل نافذة النشر)، مع اختباراته؛ "
        "وطابور الدمج يدمج طلبًا واحدًا كل مرة (إعداد GitHub). "
        "**المقيس (2026-12-04):** الطلب مدموج، وmax_entries_to_merge = 1. "
        "**لم يُقَس** RK7 (أسبوعان بلا نشر داخل النافذة بلا وسم)، و«قصر نشر-عاجل على الإصلاحات» لم يُقرَّر. "
        "لا تغيّر في الحالة أو التقدّم.",
    ),
    (
        "REP-22",
        "#1594",
        "#1594: SECURITY.md وCONTRIBUTING.md وقوالب البلاغات مع اختبار. "
        "**المقيس (2026-12-04):** الطلب مدموج، وصحّة المجتمع في GitHub 75% (كانت 50%، والمطلوب 85% فأكثر). "
        "**باقٍ:** رابط documentation في إعداد المستودع يشير إلى فرع master. "
        "لا تغيّر في الحالة أو التقدّم.",
    ),
    (
        "REP-08",
        "",
        "حُذفت دفعة أولى من 50 فرعًا محليًّا مثبتًا دمجها بإذن المالك، بعد حزمة احتياطية وقائمة بالمحذوف؛ "
        "والمشغّل صار يحذف فرعه المحلّي بعد دمج طلبه (مستودع المشغّل #319). "
        "**المقيس (2026-12-04):** git for-each-ref refs/heads = 346 فرعًا محليًّا "
        "(379 في 12-02، والمعيار 70 ثم 40). لا تغيّر في الحالة أو التقدّم.",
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
    """تُلحِق سطرَ الملاحظة وأرقامَ الطلبات بكلّ بندٍ موجودٍ حالتُه ليست «مُغلَق»؛ تُرجع رموزَ ما تغيّر."""
    changed: list[str] = []
    for code, prs, text in ITEMS:
        item = item_model.objects.filter(code=code).exclude(status=DONE).first()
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
        ("roadmap", "0111_sync_wings_deputies_notes_2026_12_03"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
