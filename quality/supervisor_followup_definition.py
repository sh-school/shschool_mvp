"""شكلُ استمارة المتابعة: ما تختلف به الأوراقُ عن بعضها (النصوصُ في ملفَّي المؤشرات)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IndicatorGroup:
    """مجالٌ (أو بندٌ) يُدمج رأسياً فوق مؤشراته؛ و`goal` نصُّ «المؤشر» في نموذج 40."""

    label: str
    items: tuple[str, ...]
    goal: str = ""


def numbered(groups: tuple[IndicatorGroup, ...]) -> tuple[tuple[int, str], ...]:
    """أرقامٌ متسلسلةٌ داخل الاستمارة كلِّها — هي المخزَّنة."""
    texts = [text for group in groups for text in group.items]
    return tuple(enumerate(texts, start=1))


@dataclass(frozen=True)
class FollowUpForm:
    """استمارةٌ واحدة: رقمُها ودورُ موظّفها ونصوصُها التي تختلف بين الأوراق."""

    code: str
    role: str
    title: str  # عنوانُ الورقة
    staff_noun: str  # «المشرف الإداري» — خانةُ الاسم ورؤوسُ الجداول
    short_noun: str  # «المشرف» — في العبارات القصيرة
    plural: str  # عنوانُ بطاقة قائمة الموظفين
    indicators: tuple[tuple[int, str], ...]
    notes_header: str = "الملاحظات"  # الفارغُ: لا عمودَ ملاحظات (نموذج 40)
    improvements_title: str = "جوانب تحتاج إلى تحسين"
    has_evidence: bool = False  # القرائنُ الآليّةُ لنموذج 19 وحدَه
    who_first: bool = False  # صفُّ الاسم قبل التوصيات السابقة
    compact: bool = False  # ورقةٌ طويلة: حشوٌ أضيقُ لصفحة A4 واحدة
    # ── ما يخصّ «متابعة الأداء الأكاديمي» (الافتراضاتُ هي سلوكُ الإداريّة) ──
    academic: bool = False
    groups: tuple[IndicatorGroup, ...] = ()
    group_header: str = ""  # «المجال» أو «البند»
    goal_header: str = ""  # «المؤشرات» في نموذج 40
    number_mode: str = "item"  # عمودُ «م»: item للمؤشر، group للمجال، none بلا عمود
    text_header: str = "مؤشرات المتابعة"
    task_header: str = "متابعة تنفيذ المهام"
    has_strengths: bool = True  # «جوانب القوة» و«جوانب تحتاج إلى تحسين»
    info_title: str = ""  # «المعلومات الأساسيّة»
    remote_label: str = ""  # غيرُ الفارغ: في الورقة «نوع المتابعة»
    has_department: bool = False
    has_year: bool = True
    recommendations_title: str = "التوصيات"
    guidance: tuple[str, ...] = ()  # أسطرٌ إرشاديةٌ تحت عنوان التوصيات
    recommendations_only_if_written: bool = False  # ورقةُ 20 بلا قسم توصيات
    sign_staff: str = "توقيع الموظف"  # الفارغُ: ورقةٌ بلا توقيع (نموذج 40)
    sign_follower: str = "اعتماد المسؤول المباشر"
    footnote: str = ""  # «تنويه» أسفل الورقة: نصٌّ فقط
    # ── «متابعة أداء القيادة العليا» (28 و41) ──
    leadership: bool = False
    sectioned: bool = False  # لكلّ مجالٍ صفُّ رأسٍ وترقيمٌ من 1 (نموذج 28)
    has_month: bool = False  # سطرُ «شهر» تحت العنوان من تاريخ المتابعة

    @property
    def section(self) -> str:
        """قسمُ الاستمارة: عليه الحصرُ في الخادم (admin أو academic أو leadership)."""
        if self.leadership:
            return "leadership"
        return "academic" if self.academic else "admin"

    @property
    def section_title(self) -> str:
        return {
            "admin": "متابعة الأداء الإداري",
            "academic": "متابعة الأداء الأكاديمي",
            "leadership": "متابعة أداء القيادة العليا",
        }[self.section]

    @property
    def merged_groups(self) -> bool:
        """عمودُ «المجال» المدمج رأسياً (لا صفوفُ الأقسام)."""
        return bool(self.groups) and not self.sectioned

    @property
    def list_url(self) -> str:
        """رابطُ القائمة في مسار التنقّل (الإداريّةُ كما كانت بلا وسيط)."""
        base = "/quality/supervisor-follow-ups/"
        return base if self.section == "admin" else f"{base}?form={self.code}"

    @property
    def has_notes(self) -> bool:
        return bool(self.notes_header)

    @property
    def has_follow_type(self) -> bool:
        return bool(self.remote_label)
