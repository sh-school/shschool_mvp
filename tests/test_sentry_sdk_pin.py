"""حارسُ سقفِ sentry-sdk في requirements.txt (W-20261123-009).

الخلل الذي يمنعه: صدر sentry-sdk 3.0.0 فركّبه CI لأنّ القيد كان `>=2.75.0` بلا سقف،
فتكسّرت اختبارات Sentry وزادت أخطاءُ mypy. هذا الاختبار يثبّت أنّ القيد يستبعد الإصدار 3
ويقبل إصدارات 2.x، فلا يعود ترقيةٌ عابرةٌ للمحوريّة إلى CI دون قرارٍ صريح.
"""

from pathlib import Path

from packaging.specifiers import SpecifierSet
from packaging.version import Version

REQUIREMENTS = Path(__file__).resolve().parent.parent / "requirements.txt"


def _sentry_specifier() -> SpecifierSet:
    """يُرجع قيدَ sentry-sdk كما هو مكتوبٌ في requirements.txt."""
    for raw in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("sentry-sdk"):
            # الاسم قد يحمل أقواساً مثل [django]؛ نأخذ ما بعد الاسم والأقواس.
            spec = line.split("]", 1)[1] if "]" in line else line[len("sentry-sdk") :]
            return SpecifierSet(spec.strip())
    raise AssertionError("sentry-sdk غائبٌ من requirements.txt")


def _sentry_lower_bound() -> Version:
    """يُرجع الحدّ الأدنى المكتوب بالمعامل `>=` في قيد sentry-sdk، محسوبًا من الملف."""
    lowers = [Version(item.version) for item in _sentry_specifier() if item.operator == ">="]
    assert len(lowers) == 1, "يجب أن يحتوي القيد على حدٍّ أدنى واحد بالمعامل >="
    return lowers[0]


def test_sentry_sdk_excludes_major_3() -> None:
    """الإصدار 3.0.0 (الذي كسر CI) يجب أن يُستبعد صراحةً بالسقف."""
    assert not _sentry_specifier().contains(Version("3.0.0"))


def test_sentry_sdk_keeps_2x_line_allowed() -> None:
    """أيّ إصدار ضمن خطّ 2.x (مثل 2.99.0) يبقى مقبولاً، فلا يُسقِط رفعُ الحدّ الأدنى القيدَ."""
    assert _sentry_specifier().contains(Version("2.99.0"))


def test_sentry_sdk_lower_bound_is_2x_and_not_below_2_75() -> None:
    """الحدّ الأدنى المكتوب في القيد إصداره الرئيسي 2، ولا يقلّ عن 2.75.0.

    يُقرأ الحدّ من الملف لا يُكتب بقيمته الحالية، فيقبل رفعه داخل خطّ 2.x،
    ويفشل إن نزل إلى ما دون 2.75.0 أو انتقل إلى الإصدار 3.
    """
    lower = _sentry_lower_bound()
    assert lower.major == 2
    assert lower >= Version("2.75.0")
