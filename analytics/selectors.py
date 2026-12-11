"""قراءاتُ لوحة التحليلات — الاستعلامُ هنا لا في العرض (طبقات).

العامُ المعروض يُختار من الخيارات وحدها: الجاريُّ وسنواتُ شعب المدرسة. فلا يُقبل ``?year=``
بقيمةٍ لا وجودَ لها في القائمة التي تراها الصفحة.
"""

from core.models import ClassGroup, School


def year_context(school: School, current: str, requested: str | None) -> tuple[str, list[str]]:
    """``(العامُ المختار، الخيارات)``.

    الخياراتُ: العامُ الجاريُّ مع السنواتِ المميّزةِ لشعب المدرسة، تنازليًّا. والمختارُ هو
    ``requested`` إن كان منها، وإلّا الجاريُّ.
    """
    stored = ClassGroup.objects.filter(school=school).values_list("academic_year", flat=True)
    years = sorted({current, *stored.distinct()}, reverse=True)
    return (requested if requested in years else current), years
