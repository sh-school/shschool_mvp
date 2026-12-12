"""الخارطة (2026-12-12): تسجيلُ ثلاثة طلباتٍ مدموجةٍ ومنشورةٍ بثلاثةِ بنودِ N- جديدة (هجرة 0127).

أمرُ المالك (2026-12-12): «حدّث الخارطة بالطلبات الثلاثة» (#1642 و#1643 و#1644).
لا بندَ في الهجرات يغطّي هذه الطلبات، فتُسجَّل بنودٌ جديدةٌ بندًا لكلّ طلب، على نمط 0091 و0102:
- كلّ بندٍ يُتخطّى صامتًا إن وُجد رقمُ طلبه في حقل pr لأيّ بندٍ قائم.
- رمزُ كلّ بندٍ أوّلُ N- شاغرٍ من N-186 فصاعدًا، يُحسب عند الإنشاء.
- لا يُعدَّل أيُّ بندٍ قائم، والعكسُ لا شيء (noop).
تعتمد على 0126.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

import datetime
from typing import Any

from django.db import migrations

STAMP = "[2026-12-12]"
FIRST_N = 186
DAY_11 = datetime.date(2026, 12, 11)
DAY_12 = datetime.date(2026, 12, 12)
DATE_BASIS = "من تواريخ الدمج؛ سُجّل 2026-12-12"

# المواصفاتُ حرفيًّا كما في مرفق المالك؛ الرمزُ لا يُثبَّت بل يُحسب عند الإنشاء.
ITEMS: tuple[dict[str, Any], ...] = (
    {
        "lane": "frontend",
        "title": "إصلاحات تنقّل من جولة الإنتاج: رابط الجدولة الذكية، و«التقييمات والدرجات»، وسنة التحليلات",
        "start_date": DAY_11,
        "end_date": DAY_11,
        "pr": "#1642",
        "criterion": (
            "رابط الجدولة الذكية لا يظهر لمن تردّه الشاشة بـ403، و«التقييمات والدرجات» تقود إلى لوحة "
            "التقييمات، وقائمة السنة في التحليلات تعرض السنة الجارية."
        ),
        "note": (
            "[2026-12-12] بند جديد. مدموج ومنشور. تحقّق 2026-12-12: الرابط القديم للتقييمات يحوّل إلى "
            "لوحتها، وقائمة السنة تبدأ بالسنة الجارية (على الإنتاج قراءةً)، ورابط الجدولة الذكية غائب "
            "عن حساب المدير وفتحها المباشر 403 (على المعاينة)."
        ),
        "sort_order": 922,
    },
    {
        "lane": "frontend",
        "title": "قائمة الشؤون الأكاديمية: إخفاء روابط الصفحات الست «قيد التطوير» حتى تُبنى",
        "start_date": DAY_11,
        "end_date": DAY_11,
        "pr": "#1643",
        "criterion": "لا رابط في القائمة إلى صفحة «قيد التطوير»، والمسارات والعروض باقية.",
        "note": (
            "[2026-12-12] بند جديد. مدموج ومنشور. تحقّق على الإنتاج قراءةً 2026-12-12: لا رابط إلى "
            "الصفحات الست، والقائمة ثلاثة أعمدة. بناء الصفحات نفسها خارج هذا البند."
        ),
        "sort_order": 923,
    },
    {
        "lane": "product",
        "title": "لوحة المدير تعرف أيام الاختبارات فتقول «يوم اختبارات» بدل تنبيه «غير مرصود»",
        "start_date": DAY_11,
        "end_date": DAY_12,
        "pr": "#1644",
        "criterion": (
            "في يوم اختبار من تقويم الوزارة أو من دورة كنترول المدرسة تظهر عبارة «يومُ اختبارات» باسمه، "
            "وتصير بطاقة «غير مرصود» بلون عادي؛ واليوم العادي كما هو."
        ),
        "note": (
            "[2026-12-12] بند جديد. مدموج ومنشور. تحقّق على الإنتاج قراءةً 2026-12-12: العبارة تظهر في "
            "يوم من اختبارات نهاية الفصل ويوم من اختبارات منتصفه، ولا تظهر في يوم عادي. أنواع الاختبار "
            "الأربعة تُحسب بقرار المالك 2026-12-11. باقٍ: يوم تختبر فيه المدرسة خارج التقويم يحتاج دورة "
            "في كنترول الاختبارات."
        ),
        "sort_order": 924,
    },
)


def _has_pr(item_model: Any, token: str) -> bool:
    """تُرجع True إن حمل بندٌ قائمٌ رقمَ الطلب بوصفه رمزًا مستقلًّا (لا جزءًا من رقم أطول)."""
    return any(token in item.pr.split() for item in item_model.objects.filter(pr__contains=token))


def _free_n_code(item_model: Any) -> str:
    """أوّلُ رمز N- شاغرٍ من FIRST_N فصاعدًا."""
    n = FIRST_N
    while item_model.objects.filter(code=f"N-{n}").exists():
        n += 1
    return f"N-{n}"


def sync(item_model: Any) -> list[str]:
    """تُنشئ بندَ كلّ طلبٍ غاب من حقول pr؛ لا تُعاد كتابةُ بندٍ موجود؛ تُرجع رموزَ ما أُنشئ."""
    created: list[str] = []
    for spec in ITEMS:
        if _has_pr(item_model, spec["pr"]):
            continue
        code = _free_n_code(item_model)
        item_model.objects.create(
            code=code,
            src="N",
            lane=spec["lane"],
            title=spec["title"],
            status="done",
            progress=100,
            start_date=spec["start_date"],
            end_date=spec["end_date"],
            date_basis=DATE_BASIS,
            effort=1.0,
            deps="",
            criterion=spec["criterion"],
            gate="",
            pr=spec["pr"],
            ref="",
            note=spec["note"],
            sort_order=spec["sort_order"],
        )
        created.append(code)
    return created


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن، كما في 0091 و0126،
    # وإلّا زُرعت البنودُ الثلاثة في كلّ قاعدةِ اختبارٍ تُبنى بالهجرات.
    if not item_model.objects.exists():
        return
    sync(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0126_close_rep02_rd4_note_pul01_2026_12_09"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
