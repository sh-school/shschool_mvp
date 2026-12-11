"""بحثٌ بالمسمّى الوظيفي عبر أربعة مصادر (W-20261210-003) — قراءةٌ فقط بلا هجرة.

المفتاحُ نقيٌّ فوق `_key` القائمة؛ والفهرسُ خمسةُ استعلاماتٍ مميّزة تُجمَّع في بايثون؛ وجلبُ السجلات
بـ`__in` على القيم الخام لا بتسويةٍ في SQL. لا يُكتب مسمًّى ولا اسمٌ في أيّ سجلّ.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from django.db.models import Count, QuerySet

from core.academic_calendar import academic_year_for_school
from core.models import Membership, School

from .models.committee import QualityCommitteeMember
from .models.operational import ExecutorMapping, OperationalProcedure
from .presentation import procedure_status_tone
from .school_plan_action_status import current_month
from .school_plan_actions_selectors import _cells, _columns, _live_months, pilot_actions
from .school_plan_actions_services import _key
from .school_plan_timing import year_months
from .school_plans_catalog import BY_CODE, PLAN_CONTENT_PILOT_CODES

#: حدُّ نصّ البحث، وعددُ عناصر قائمة الاختيار، وصفوفُ كلّ قسم.
QUERY_MAX = 100
CHOICES_MAX = 50
ROWS_MAX = 200

PLANS, OPS, STAFF, MAPPING, COMMITTEE = "plans", "ops", "staff", "mapping", "committee"
SOURCES = (PLANS, OPS, STAFF, MAPPING, COMMITTEE)


def title_key(text: str) -> str:
    """مفتاحُ المطابقة: `_key` ثم نزعُ «ال» من أول كلّ كلمةٍ أطولَ من 3 (لا «لل» ولا «وال»)."""
    words = _key(text or "").split()
    return " ".join(w[2:] if len(w) > 3 and w.startswith("ال") else w for w in words)


@dataclass
class TitleEntry:
    """مسمًّى موحَّدُ المفتاح: قيمُه الخام وأعدادُ صفوفه في كلّ مصدر."""

    key: str
    raws: dict[str, set[str]] = field(default_factory=lambda: {s: set() for s in SOURCES})
    counts: Counter[str] = field(default_factory=Counter)
    frequency: Counter[str] = field(default_factory=Counter)

    @property
    def label(self) -> str:
        """الأكثرُ تكرارًا، وعند التعادل الأقصرُ ثم الأسبقُ أبجديًّا."""
        return min(self.frequency, key=lambda v: (-self.frequency[v], len(v), v))

    @property
    def variants(self) -> list[str]:
        return sorted(v for v in self.frequency if v != self.label)

    def total(self, *sources: str) -> int:
        return sum(self.counts[s] for s in sources)


def _section_codes(sections: tuple[str, ...]) -> list[str]:
    """رموزُ خطط البوّابة التي قسمُها ضمن أقسام المستخدم (القسمُ خاصيةٌ محسوبةٌ لا حقل)."""
    return [c for c in PLAN_CONTENT_PILOT_CODES if BY_CODE[c].section in sections]


def _sources(
    school: School, year: str, sections: tuple[str, ...]
) -> dict[str, tuple[QuerySet[Any], str]]:
    """لكلّ مصدرٍ استعلامُه بقيوده واسمُ حقل المسمّى فيه."""
    return {
        PLANS: (pilot_actions(school, year, _section_codes(sections)), "executor_text"),
        OPS: (
            OperationalProcedure.objects.filter(school=school, academic_year=year),
            "executor_norm",
        ),
        STAFF: (
            Membership.objects.filter(school=school, is_active=True).exclude(job_title=""),
            "job_title",
        ),
        MAPPING: (
            ExecutorMapping.objects.filter(school=school, academic_year=year),
            "executor_norm",
        ),
        COMMITTEE: (
            QualityCommitteeMember.objects.filter(
                school=school, academic_year=year, is_active=True
            ),
            "job_title",
        ),
    }


def titles_index(school: School, sections: tuple[str, ...]) -> dict[str, TitleEntry]:
    """مفتاحٌ ← مسمًّاه؛ خمسةُ استعلاماتٍ مميّزةٍ لا تزيد بعدد الصفوف، والمفتاحُ الفارغ يُهمل."""
    year = academic_year_for_school(school)
    index: dict[str, TitleEntry] = {}
    for source, (queryset, column) in _sources(school, year, sections).items():
        grouped = queryset.values(column).annotate(n=Count("pk")).order_by()
        for raw, count in grouped.values_list(column, "n"):
            key = title_key(raw)
            if not key:
                continue
            entry = index.setdefault(key, TitleEntry(key))
            entry.raws[source].add(raw)
            entry.counts[source] += count
            entry.frequency[raw] += count
    return index


@dataclass
class Resolution:
    """نتيجةُ مطابقة النصّ: `form` أو `selected` أو `choose` أو `none`."""

    state: str
    selected: TitleEntry | None = None
    choices: list[TitleEntry] = field(default_factory=list)
    matches: int = 0


def clean_query(raw: str) -> str:
    return (raw or "").strip()[:QUERY_MAX]


def resolve(index: dict[str, TitleEntry], q: str) -> Resolution:
    """نصٌّ أقصرُ من حرفين: النموذجُ وحدَه؛ مفتاحٌ مطابقٌ تمامًا يُختار؛ وإلا ما يحويه."""
    qk = title_key(q)
    if len(qk) < 2:
        return Resolution("form")
    if qk in index:
        return Resolution("selected", index[qk])
    found = sorted((e for k, e in index.items() if qk in k), key=lambda e: e.label)
    if not found:
        return Resolution("none")
    if len(found) == 1:
        return Resolution("selected", found[0])
    return Resolution("choose", choices=found[:CHOICES_MAX], matches=len(found))


def search_page(school: School, sections: tuple[str, ...], raw_query: str) -> dict[str, Any]:
    """سياقُ الصفحة كاملًا: الفهرسُ والمطابقةُ وسجلاتُ المسمّى المختار إن وُجد."""
    q = clean_query(raw_query)
    index = titles_index(school, sections)
    result = resolve(index, q)
    context: dict[str, Any] = {
        "q": q,
        "state": result.state,
        "labels": sorted(e.label for e in index.values()),
        "title_count": len(index),
        "query_max": QUERY_MAX,
        "choices": result.choices,
        "matches": result.matches,
        "choices_max": CHOICES_MAX,
        "entry": result.selected,
    }
    if result.selected is not None:
        context.update(records(school, result.selected, sections))
        context["label"] = result.selected.label
        context["variants"] = result.selected.variants
    return context


def _plan_rows(school: School, entry: TitleEntry, sections: tuple[str, ...]) -> dict[str, Any]:
    """أعمدةُ أشهر العام وصفوفُ إجراءات الخطط؛ خانةُ كلّ شهر والمتأخرُ منها من `_cells` نفسها."""
    year = academic_year_for_school(school)
    columns = year_months(year)
    actions = (
        pilot_actions(school, year, _section_codes(sections))
        .filter(executor_text__in=entry.raws[PLANS])
        .select_related("plan", "executor_user")
        .prefetch_related(_live_months())
        .order_by("plan__code", "row_order")[:ROWS_MAX]
    )
    current = current_month()
    rows: list[dict[str, Any]] = []
    for action in actions:
        cells = _cells(action, columns, current)
        rows.append({"action": action, "cells": cells, "late": sum(1 for c in cells if c["late"])})
    return {"columns": _columns(columns), "rows": rows}


def records(school: School, entry: TitleEntry, sections: tuple[str, ...]) -> dict[str, Any]:
    """سجلاتُ المسمّى المختار في الأقسام الأربعة؛ عددُ الاستعلامات ثابتٌ (ستةٌ مع جلب الأشهر)."""
    year = academic_year_for_school(school)
    ops = (
        OperationalProcedure.objects.filter(
            school=school, academic_year=year, executor_norm__in=entry.raws[OPS]
        )
        .select_related("executor_user")
        .order_by("number")[:ROWS_MAX]
    )
    members = list(
        Membership.objects.filter(school=school, is_active=True, job_title__in=entry.raws[STAFF])
        .select_related("user", "role")
        .order_by("user__full_name")
    )
    mappings = list(
        ExecutorMapping.objects.filter(
            school=school, academic_year=year, executor_norm__in=entry.raws[MAPPING]
        )
        .select_related("user")
        .order_by("executor_norm")
    )
    committee = (
        QualityCommitteeMember.objects.filter(
            school=school, academic_year=year, is_active=True, job_title__in=entry.raws[COMMITTEE]
        )
        .select_related("user")
        .order_by("committee_type", "responsibility")[:ROWS_MAX]
    )
    plan = _plan_rows(school, entry, sections)
    holders: dict[Any, Membership] = {}
    for member in members:
        holders.setdefault(member.user_id, member)  # دون تكرار للمستخدم
    has_work = bool(entry.counts[PLANS] or entry.counts[OPS])
    return {
        "plan_columns": plan["columns"],
        "plan_rows": plan["rows"],
        "ops": [{"proc": p, "tone": procedure_status_tone(p.status)} for p in ops],
        "holders": list(holders.values()),
        "mappings": mappings,
        "committee": list(committee),
        "unlinked": has_work and not any(m.user_id for m in mappings),
        "counts": {
            PLANS: entry.counts[PLANS],
            OPS: entry.counts[OPS],
            STAFF: len(holders) + len(mappings),
            COMMITTEE: entry.counts[COMMITTEE],
        },
        "rows_max": ROWS_MAX,
    }
