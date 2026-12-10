"""ترجمةُ «توقيت التنفيذ» إلى أشهر العام الدراسي (W-20261210-001) — دوالُّ نقيّةٌ بلا قاعدة بيانات."""

from __future__ import annotations

import re
from datetime import date

from core.sorting import normalise_arabic

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

MESSAGE = "توقيت غير معروف: اكتب إحدى العبارات الأربع أو أسماء الأشهر"

#: أسماءُ الأشهر بترتيب العام الدراسي: (الاسم كما يظهر، رقم الشهر الميلادي).
MONTH_NAMES: tuple[tuple[str, int], ...] = (
    ("سبتمبر", 9),
    ("أكتوبر", 10),
    ("نوفمبر", 11),
    ("ديسمبر", 12),
    ("يناير", 1),
    ("فبراير", 2),
    ("مارس", 3),
    ("أبريل", 4),
    ("مايو", 5),
    ("يونيو", 6),
)
YEAR_ORDER: tuple[int, ...] = tuple(number for _name, number in MONTH_NAMES)

_ALL = tuple(name for name, _n in MONTH_NAMES)

#: العباراتُ الأربع من جدول المدير حرفيًّا (أكتوبرُ في الثالثة والرابعة معًا كما كتب).
PHRASES: dict[str, tuple[str, ...]] = {
    "طوال العام الدراسي": _ALL,
    "طوال العام": _ALL,
    "نصف سنوي": ("ديسمبر", "يونيو"),
    "ربع سنوي بعد كل اختبار": ("أكتوبر", "يناير", "مارس", "يونيو"),
    "ربع سنوي قبل كل اختبار": ("أكتوبر", "ديسمبر", "فبراير", "مايو"),
}


class TimingError(ValueError):
    """توقيتٌ لا يُترجم — رسالتُه عربيةٌ قصيرة."""


def _norm(text: str) -> str:
    return " ".join(normalise_arabic(text.translate(_DIGITS)).split())


_BY_NORM: dict[str, int] = {_norm(name): number for name, number in MONTH_NAMES}
_NAME_OF: dict[int, str] = {number: name for name, number in MONTH_NAMES}
_PHRASES_NORM: dict[str, tuple[str, ...]] = {_norm(k): v for k, v in PHRASES.items()}
_EDGE = " \t.,;:،؛-–—()[]"
_YEAR = re.compile(r"^\d{4}$")
_SPAN = re.compile(r"^(\d{4})\s*[-/]\s*(\d{4})$")


def _years(academic_year: str) -> tuple[int, int]:
    first, _sep, second = academic_year.partition("-")
    return int(first), int(second)


def month_date(number: int, academic_year: str) -> date:
    """اليومُ الأول من الشهر في سنته من العام الدراسي (سبتمبر–ديسمبر الأولى، والباقي الثانية)."""
    first, second = _years(academic_year)
    return date(first if number >= 9 else second, number, 1)


def year_months(academic_year: str) -> list[date]:
    """أشهرُ العام العشرة بالترتيب (سبتمبر إلى يونيو)."""
    return [month_date(number, academic_year) for number in YEAR_ORDER]


def month_label(month: date) -> str:
    return _NAME_OF[month.month]


def _from_names(names: tuple[str, ...], academic_year: str) -> list[date]:
    return sorted({month_date(_BY_NORM[_norm(n)], academic_year) for n in names})


def _split_words(text: str) -> list[str]:
    """كلماتُ التوقيت بعد فصل الفواصل، وتجريدِ «و» العاطفة من أول اسم الشهر فقط."""
    words: list[str] = []
    for raw in re.split(r"[\s،,\-]+", text):
        if not raw or raw == "و":
            continue
        if raw not in _BY_NORM and raw.startswith("و") and raw[1:] in _BY_NORM:
            raw = raw[1:]
        words.append(raw)
    return words


def _from_month_list(cleaned: str, academic_year: str) -> list[date]:
    found: set[date] = set()
    current: int | None = None
    for word in _split_words(cleaned):
        if word in _BY_NORM:
            current = _BY_NORM[word]
            found.add(month_date(current, academic_year))
        elif _YEAR.match(word) and current is not None:
            if month_date(current, academic_year).year != int(word):
                raise TimingError("سنة الشهر لا تطابق العام الدراسي")
            current = None
        else:
            raise TimingError(MESSAGE)
    if not found:
        raise TimingError(MESSAGE)
    return sorted(found)


def months_for(text: str, academic_year: str) -> list[date]:
    """أشهرُ التوقيت مرتبةً بلا تكرار، أو `TimingError`."""
    cleaned = _norm(text).strip(_EDGE)
    if not cleaned:
        raise TimingError(MESSAGE)
    # العبارةُ للنصّ كلِّه، ويُقبل بعدها ذكرُ العام نفسه.
    for phrase, names in _PHRASES_NORM.items():
        if cleaned == phrase:
            return _from_names(names, academic_year)
        if cleaned.startswith(phrase + " "):
            span = _SPAN.match(cleaned[len(phrase) :].strip(_EDGE))
            if span and (int(span.group(1)), int(span.group(2))) == _years(academic_year):
                return _from_names(names, academic_year)
            raise TimingError(MESSAGE)
    return _from_month_list(cleaned, academic_year)
