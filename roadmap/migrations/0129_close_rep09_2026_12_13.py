"""الخارطة (2026-12-13): إغلاق REP-09 بقرار المالك بعد التقليم الأسبوعي (هجرة 0129).

أمرُ المالك (2026-12-06): «يُغلق مع ذكر النقص»، و«آليًّا بعد تقليم 12-13».
يُغلق البند بالتنازل عن جزء من دليل الدفعتين الأوليين، ويُذكر النقصُ في ملاحظته بنصٍّ ثابت.

الحارسة: يُعدَّل البندُ إن كان موجودًا وحالتُه ليست «مُغلَق» (done)، وإلّا لا يُمسّ.
- الحالة: done والتقدّم 100؛ وتاريخُ النهاية الموجود يبقى، والفارغ يصير 2026-12-13.
- يُضاف #1617 إلى الحقل pr دون تكرار، وسطرُ الملاحظة يُلحَق مرّةً واحدةً فقط.
- لا يتغيّر start_date ولا gate ولا criterion ولا title ولا أي بند آخر.
- العكس: لا شيء (noop)، وقاعدةٌ بلا بنود: لا شيء يُزامَن.
- تعتمد على 0128_sync_job_title_search_2026_12_12.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from datetime import date
from typing import Any

from django.db import migrations

STAMP = "[2026-12-13]"
DONE = "done"
PROGRESS_DONE = 100
CLOSE_DATE = date(2026, 12, 13)

# البندُ الوحيد: REP-09، ورقمُ الطلب الواجب إضافته إلى pr.
REP09 = "REP-09"
REP09_PR = "#1617"
# نصُّ سطر الملاحظة بعد الختم، منسوخٌ حرفيًّا من المواصفة.
REP09_TEXT = (
    "يُغلق بقرار المالك (2026-12-06) بعد التقليم الأسبوعي، مع تنازله عن جزء من دليل الدفعتين الأوليين. "
    "**المقيس (2026-12-13):** git worktree list = 4 شجرة، ومرشّحو RK3 = 0؛ "
    "والأداة منذ #1617 لا تعدّ شجرة حيّة أو فيها تغييرات غير مودَعة مرشّحةً. "
    "أُزيلت في 2026-12-06 بيد المالك 26 شجرة خاملة (لا نشاط منذ 7 أيام فأكثر) "
    "بعد حفظ رؤوسها وفروعها في حزمة متحقَّق منها ونسخ غير المودَع فيها، "
    "وأعاد السكربت لحظة الإزالة فحص الرأس والملفات وقفل المهمة والحاويات؛ "
    "ومعها 10 مجلّدات يتيمة و73 ملفًّا سائبًا ونسخ .env الزائدة الثلاث بعد تسجيل بصمتها. "
    "وحُذف من بقايا البيئة بسكربت المالك في 2026-12-05 و2026-12-06: "
    "193 قاعدة جلسة و12 قاعدة اختبار و12 جيل معاينة قديمًا و10 شبكات والحاويتان المتوقّفتان؛ "
    "وحذف التقليم الأسبوعي (2026-12-13 02:54) 21 قاعدة و1 شبكة. "
    "وحاويتان متوقّفتان باقيتان على الجهاز من مشروع آخر خارج نطاق البند. "
    "**نقص الدليل (بتنازل المالك):** سجلّ الدفعة الأولى (65 شجرة) بلا فحص حاويات، "
    "وسجلّ الثانية (11 شجرة) بلا آخر نشاط ولا حاويات؛ "
    "ولا حاوية اليوم لأي شجرة مُزالة، وفروعها كلها محفوظة في حزم."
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


def close_rep09(item_model: Any) -> list[str]:
    """تُغلق REP-09 إن كان موجودًا وحالتُه ليست «مُغلَق»؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=REP09).exclude(status=DONE).first()
    if item is None:
        return []
    item.status = DONE
    item.progress = PROGRESS_DONE
    # إن كان للبند تاريخُ نهايةٍ سابقٌ يبقى كما هو.
    if item.end_date is None:
        item.end_date = CLOSE_DATE
    item.note = _append_note(item.note, REP09_TEXT)
    item.pr = _add_pr(item.pr, REP09_PR)
    item.save(update_fields=["status", "progress", "end_date", "note", "pr", "updated_at"])
    return [REP09]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    close_rep09(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0128_sync_job_title_search_2026_12_12"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
