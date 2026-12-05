"""الخارطة (2026-12-05): إغلاق REP-22 «حوكمة المستودع» بعد اكتمال أجزائه ودليل حارس الوسم (هجرة 0119).

أمرُ المالك (2026-12-05): «إغلاق بشرط الدليل».
يُغلَق البندُ REP-22 بعد أن صارت أجزاؤه كلُّها منجزةً ومُقاسةً.

الحقول المحدّثة: status وprogress وend_date وnote وpr وupdated_at فقط.
لا يتغيّر start_date ولا gate ولا criterion ولا title ولا أي بند آخر.

الحارسةُ: يُعدَّل البندُ إن كان موجودًا وحالتُه ليست «مُغلَق» (done)، وإلّا لا يُمسّ.
- status = done وprogress = 100، وend_date الموجود يبقى، وإن كان فارغًا يصير 2026-12-05.
- سطرُ الملاحظة يُلحَق مرّةً واحدةً فقط، فإعادةُ التشغيل لا تكرّره.
- تُضاف إلى pr الأرقام الناقصة فقط دون تكرار، وإن تجاوز الحقلُ 64 حرفًا يبقى كما هو.
- العكس: لا شيء (noop) كبقية هجرات المزامنة.
- قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
- تعتمد على 0118 (آخر هجرة في main).

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

from datetime import date
from typing import Any

from django.db import migrations

STAMP = "[2026-12-05]"
# البندُ الوحيد: REP-22، وحالتُه قبل الإغلاق ليست «مُغلَق».
CODE = "REP-22"
DONE = "done"
PROGRESS_DONE = 100
CLOSE_DATE = date(2026, 12, 5)
# الأرقامُ الناقصةُ التي تُضاف إلى الحقل pr (بلا تكرار).
PRS = "#1609 #1611 #1612 #1613 #1614"
# نصُّ سطر الملاحظة بعد الختم، منسوخٌ حرفيًّا من المواصفة.
TEXT = (
    "يُغلق: أجزاء العنوان والمعيار كلها منجزة. "
    "CODEOWNERS يغطّي .github/** وscripts/deploy_window.py (#1609)؛ "
    "وSECURITY.md وCONTRIBUTING والقوالب (#1594)؛ "
    "ورابط documentation صار على main بضبط homepage في إعداد المستودع؛ "
    "وبروتوكول «اعتماد ثلاثة أقسام» حُسم باستبداله بوصف البوّابة الفعلية (#1611 و#1613) "
    "وحذف سطره من change-approval.md (#1614). "
    "**المقيس (2026-12-05):** صحّة المجتمع في GitHub = 87% (المعيار 85% فأكثر)؛ "
    "وحارس «وسمُ تعديل البوّابة» (#1612) فحص مطلوب في حماية main منذ 2026-12-05، "
    "وحجب #1613 بلا الوسم ومرّ به. "
    "الوسم يضعه المالك بالعُرف لأن الطلبات بحساب واحد."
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


def close(item_model: Any) -> list[str]:
    """تُغلق REP-22 إن كان موجودًا وحالتُه ليست «مُغلَق»، وتُلحِق سطرَ الملاحظة مرّةً واحدةً؛ تُرجع رموزَ ما تغيّر."""
    item = item_model.objects.filter(code=CODE).exclude(status=DONE).first()
    if item is None:
        return []
    line = f"{STAMP} {TEXT}"
    new_note = item.note if line in item.note else f"{item.note}\n{line}".strip()
    new_pr = _add_pr(item.pr, PRS)
    item.status = DONE
    item.progress = PROGRESS_DONE
    # إن كان للبند تاريخُ نهايةٍ سابقٌ يبقى كما هو.
    if item.end_date is None:
        item.end_date = CLOSE_DATE
    item.note = new_note
    item.pr = new_pr
    item.save(update_fields=["status", "progress", "end_date", "note", "pr", "updated_at"])
    return [CODE]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن.
    if not item_model.objects.exists():
        return
    close(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0118_sync_rep22_2026_12_05"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
