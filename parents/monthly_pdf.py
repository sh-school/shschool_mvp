"""تقريرُ الطالب الشهريّ (W-20261129-004): تجميعُ بياناته من الرصد وتوليدُ PDF صفحةً واحدة.

لا يمرّ إلى القالب كائنُ الطالب بل اسمُه وشعبتُه وحدَهما — فلا طريقَ للرقم الشخصيّ إلى الملف.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from django.http import HttpRequest
from django.template.loader import render_to_string

from core.models import Membership, School
from core.pdf_utils import render_pdf_bytes
from core.print_school import use_school

from .models import MonthlyReportCycle, MonthlyReportEntry

TEMPLATE = "parents/monthly/student_report_pdf.html"
BLANK = "—"

ACADEMIC_LABELS = dict(MonthlyReportEntry.ACADEMIC)
BEHAVIOR_LABELS = dict(MonthlyReportEntry.BEHAVIOR)
NOTE_LABELS = dict(MonthlyReportEntry.NOTES)
#: ممتاز = 5 … ضعيف = 1.
POINTS = {key: 5 - index for index, (key, _label) in enumerate(MonthlyReportEntry.ACADEMIC)}
STRONG = {"excellent", "very_good"}
NEEDS_FOLLOWUP = {"fair", "weak"}
UNCOMMITTED = {"uncommitted_sometimes", "uncommitted_passive"}

NOTE_ADVICE = {
    "inattention": "نرجو حث ابنكم على الانتباه داخل الصف ومتابعة ذلك معه.",
    "sleeping": "نرجو التأكد من حصول ابنكم على ساعات نوم كافية.",
    "no_tools": "نرجو التأكد من إحضار ابنكم أدواته المدرسية يوميا.",
    "interrupting": "نرجو توجيه ابنكم إلى احترام آداب الحوار وعدم مقاطعة الحصة.",
    "absent": "غياب ابنكم متكرر ويؤثر في تحصيله، نرجو مراجعة المدرسة لمعرفة السبب ومعالجته.",
}
PRAISE = "نشكر لكم متابعتكم، ونرجو الاستمرار في تشجيع ابنكم."


@dataclass
class SubjectLine:
    subject: str
    academic: str = ""
    behavior: str = ""
    notes: tuple[str, ...] = ()

    @property
    def academic_label(self) -> str:
        return ACADEMIC_LABELS.get(self.academic, BLANK)

    @property
    def behavior_label(self) -> str:
        return BEHAVIOR_LABELS.get(self.behavior, BLANK)

    @property
    def uncommitted(self) -> bool:
        return self.behavior in UNCOMMITTED

    @property
    def notes_label(self) -> str:
        return "، ".join(NOTE_LABELS[n] for n in self.notes if n in NOTE_LABELS) or BLANK


@dataclass
class StudentReport:
    student_id: Any
    name: str
    class_label: str
    lines: list[SubjectLine]

    @property
    def average(self) -> float | None:
        points = [POINTS[line.academic] for line in self.lines if line.academic in POINTS]
        return sum(points) / len(points) if points else None

    @property
    def average_label(self) -> str:
        average = self.average
        return BLANK if average is None else f"{average:.1f} من 5"

    @property
    def overall_academic(self) -> str:
        average = self.average
        if average is None:
            return BLANK
        # التقريبُ إلى أقرب درجةٍ (النصفُ إلى الأعلى).
        rounded = int(average + 0.5)
        return next(ACADEMIC_LABELS[key] for key, value in POINTS.items() if value == rounded)

    @property
    def _behavior_key(self) -> str:
        """السلوكُ الأكثرُ تكراراً بين المواد، وعند التساوي الأدنى."""
        counts = Counter(line.behavior for line in self.lines if line.behavior in BEHAVIOR_LABELS)
        if not counts:
            return ""
        order = list(BEHAVIOR_LABELS)
        return max(counts, key=lambda key: (counts[key], order.index(key)))

    @property
    def overall_behavior(self) -> str:
        return BEHAVIOR_LABELS.get(self._behavior_key, BLANK)

    @property
    def overall_uncommitted(self) -> bool:
        return self._behavior_key in UNCOMMITTED

    @property
    def strengths(self) -> list[str]:
        return [line.subject for line in self.lines if line.academic in STRONG]

    @property
    def followups(self) -> list[str]:
        return [line.subject for line in self.lines if line.academic in NEEDS_FOLLOWUP]

    @property
    def advice(self) -> list[str]:
        chosen = {note for line in self.lines for note in line.notes}
        items = [text for key, text in NOTE_ADVICE.items() if key in chosen]
        if self.followups:
            items.append(f"نرجو متابعة مذاكرة ابنكم في: {'، '.join(self.followups)}.")
        return items or [PRAISE]


@dataclass(frozen=True)
class Signers:
    """اسما الموقِّعَين في خانتَي التوقيع — نصّان فقط: لا كائنُ مستخدمٍ ولا رقمٌ شخصيّ.

    الفارغُ يعني أن الخانة تُطبع بلا اسم (مسمّىً ومساحةً وخطّاً).
    """

    principal: str = ""
    vice_academic: str = ""


def signers_for(school: School) -> Signers:
    """يُحسب مرّةً لكلّ دورة: المديرُ من `School.principal`، والنائبُ الأكاديميّ أقدمُ عضويةٍ نشطةٍ بدور `vice_academic`.

    أيُّ غيابٍ يترك خانتَه فارغةً ولا يُفشل التوليد.
    """
    principal = school.principal
    vice = (
        Membership.objects.current()
        .filter(school=school, is_active=True, role__name="vice_academic")
        .select_related("user")
        .order_by("joined_at", "id")
        .first()
    )
    return Signers(
        principal=(principal.full_name or "") if principal is not None else "",
        vice_academic=(vice.user.full_name or "") if vice is not None else "",
    )


def report_html(
    cycle: MonthlyReportCycle,
    report: StudentReport,
    request: HttpRequest | None = None,
    signers: Signers | None = None,
) -> str:
    """`request` للمعاينة على الشاشة (شريطُ الرجوع)؛ التوليدُ الخلفيّ بلا طلب.

    `signers` يُمرَّر من التوليد ليُحسب مرّةً للدورة كلّها؛ وغيابُه (المعاينة) يحسبه الآن.
    """
    if signers is None:
        signers = signers_for(cycle.school)
    context = {"school": cycle.school, "cycle": cycle, "report": report, "signers": signers}
    return render_to_string(TEMPLATE, context, request)


def report_pdf(
    cycle: MonthlyReportCycle, report: StudentReport, signers: Signers | None = None
) -> bytes:
    with use_school(cycle.school):
        return render_pdf_bytes(report_html(cycle, report, signers=signers))
