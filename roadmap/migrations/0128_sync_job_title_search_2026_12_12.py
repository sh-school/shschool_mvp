"""الخارطة (2026-12-12): تسجيلُ صفحة «بحث بالمسمى الوظيفي» المدموجة والمنشورة ببندِ N- جديد (هجرة 0128).

أمرُ المالك (2026-12-12): «أضف #1640 و#1641 إلى الخارطة أيضًا».
لا بندَ في الهجرات يغطّي هذين الطلبين، و#1641 تحسينٌ لصفحة #1640 نفسها، فيُسجَّلان في بندٍ واحد:
- يُتخطّى البندُ صامتًا إن وُجد #1640 أو #1641 في حقل pr لأيّ بندٍ قائم.
- رمزُ البند أوّلُ N- شاغرٍ من N-186 فصاعدًا، يُحسب عند الإنشاء.
- لا يُعدَّل أيُّ بندٍ قائم، والعكسُ لا شيء (noop).
تعتمد على 0127.

**المستودعُ عامّ:** نصوصٌ محايدةٌ بلا تفاصيلَ زائدة.
"""

import datetime
from typing import Any

from django.db import migrations

STAMP = "[2026-12-12]"
FIRST_N = 186
DAY_11 = datetime.date(2026, 12, 11)
DATE_BASIS = "من تواريخ الدمج؛ سُجّل 2026-12-12"

# أرقامُ الطلبين؛ يُتخطّى البندُ إن حمل أيٌّ منهما في حقل pr لأيّ بندٍ قائم.
PRS: tuple[str, ...] = ("#1640", "#1641")

# المواصفةُ حرفيًّا كما في مرفق المالك؛ الرمزُ لا يُثبَّت بل يُحسب عند الإنشاء.
ITEM: dict[str, Any] = {
    "lane": "product",
    "title": "صفحة «بحث بالمسمى الوظيفي» في قسم الخطط: ما يخصّ المسمى من الإجراءات والموظفين واللجان",
    "start_date": DAY_11,
    "end_date": DAY_11,
    "pr": "#1640 #1641",
    "criterion": (
        "المدير والنائبان، كلٌّ بحسب قسمه، يختارون مسمًّى أو يكتبون جزءًا منه، فتظهر إجراءات الخطط "
        "المدرسية بحالة كل أشهرها وتأخّرها، وإجراءات الخطة التشغيلية، والموظفون واللجان بهذا المسمى، "
        "بإملاء موحَّد."
    ),
    "note": (
        "[2026-12-12] بند جديد. مدموج ومنشور. تحقّق على الإنتاج قراءةً 2026-12-11: صفحات المسمّيات "
        "كلها تفتح، وأعمدة الأشهر من سبتمبر إلى يونيو وعمود «أشهر متأخرة» حاضرة، والكتابة الجزئية "
        "والهمزات و«ال» تطابق. لم يُقَس ببيانات حقيقية: الإنتاج بلا إجراءات خطط ولا خطة تشغيلية "
        "للعام الجاري بعد."
    ),
    "sort_order": 925,
}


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
    """تُنشئ بندَ الطلبين إن غابا من حقول pr؛ لا تُعاد كتابةُ بندٍ موجود؛ تُرجع رموزَ ما أُنشئ."""
    if any(_has_pr(item_model, token) for token in PRS):
        return []
    code = _free_n_code(item_model)
    item_model.objects.create(
        code=code,
        src="N",
        lane=ITEM["lane"],
        title=ITEM["title"],
        status="done",
        progress=100,
        start_date=ITEM["start_date"],
        end_date=ITEM["end_date"],
        date_basis=DATE_BASIS,
        effort=1.0,
        deps="",
        criterion=ITEM["criterion"],
        gate="",
        pr=ITEM["pr"],
        ref="",
        note=ITEM["note"],
        sort_order=ITEM["sort_order"],
    )
    return [code]


def forwards(apps: Any, schema_editor: Any) -> None:
    item_model = apps.get_model("roadmap", "RoadmapItem")
    # قاعدةٌ بلا بنود (اختبار، شجرةٌ جديدة): لا شيء يُزامَن، كما في 0091 و0126 و0127،
    # وإلّا زُرع البندُ في كلّ قاعدةِ اختبارٍ تُبنى بالهجرات فتنكسر اختباراتُ الترقيم.
    if not item_model.objects.exists():
        return
    sync(item_model)


class Migration(migrations.Migration):
    dependencies = [
        ("roadmap", "0127_sync_tour_fixes_exam_days_2026_12_12"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
