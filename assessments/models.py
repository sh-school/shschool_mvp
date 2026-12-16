"""
assessments/models.py
المرحلة 3 — نظام التقييمات والاختبارات

الهيكل الصحيح للتقييم في المدارس الحكومية القطرية (مواصفات وزارة التعليم):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
الفصل الأول  (40 درجة من أصل 100 سنوي)
  الباقة P1 — منتصف الفصل الأول  : 15 درجة  (15% من ال100 = 37.5% من ال40)
  الباقة P2 — نهاية الفصل الأول  : 20 درجة  (20% من ال100 = 50%   من ال40)
  الباقة AW — أعمال مستمرة ف1    :  5 درجات  (5%  من ال100 = 12.5% من ال40)

الفصل الثاني (60 درجة من أصل 100 سنوي)
  الباقة P3 — منتصف الفصل الثاني : 15 درجة  (15% من ال100 = 25%    من ال60)
  الباقة P4 — نهاية الفصل الثاني : 40 درجة  (40% من ال100 = 66.67% من ال60)
  الباقة AW — أعمال مستمرة ف2    :  5 درجات  (5%  من ال100 = 8.33%  من ال60)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
المجموع السنوي = 15+20+5 (ف1) + 15+40+5 (ف2) = 100
درجة النجاح السنوية = 50 من 100
"""

import uuid
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from core.academic_calendar import default_academic_year
from core.domain.grades import (
    CANCEL_BASIS_CHOICES,
    GATE_CHOICES,
    MARK_CHOICES,
    MISCONDUCT_EXAM_CHOICES,
    RESULT_STATUS_CHOICES,
    STANDING_CHOICES,
    default_has_pass_mark,
    letter_of,
)
from core.fields import EncryptedTextField
from core.models import ClassGroup, CustomUser, School
from core.models.academic import grade_number
from operations.models import Subject

from .querysets import (
    AnnualResultQuerySet,
    AssessmentGradeQuerySet,
    SubjectResultQuerySet,
)


def _uuid():
    return uuid.uuid4()


# ─────────────────────────────────────────────────────────────
# 1. إعداد المادة للفصل الدراسي
# ─────────────────────────────────────────────────────────────


class SubjectClassSetup(models.Model):
    """ربط المادة بالفصل والمعلم المسؤول للعام الدراسي"""

    id = models.UUIDField(primary_key=True, default=_uuid, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="subject_setups", verbose_name="المدرسة"
    )
    subject = models.ForeignKey(
        Subject, on_delete=models.CASCADE, related_name="class_setups", verbose_name="المادّة"
    )
    class_group = models.ForeignKey(
        ClassGroup, on_delete=models.CASCADE, related_name="subject_setups", verbose_name="الشعبة"
    )
    teacher = models.ForeignKey(
        CustomUser,
        on_delete=models.PROTECT,
        related_name="subject_setups",
        verbose_name="المعلم المسؤول",
    )
    academic_year = models.CharField(
        max_length=9, default=default_academic_year, verbose_name="العام الدراسي"
    )
    is_active = models.BooleanField(default=True, verbose_name="نشط")
    #: أللمادّة نهايةٌ صغرى في هذا الصفّ؟ فارغٌ = من ملحق السياسة (`default_has_pass_mark`).
    has_pass_mark = models.BooleanField(
        null=True,
        blank=True,
        verbose_name="مادة نجاح ورسوب",
        help_text=(
            "فارغ: من ملحق سياسة التقييم (الفنية للسابع–التاسع، والبدنية للثاني عشر، "
            "والبرامج الإثرائية ليست مواد نجاح ورسوب). يُصرَّح هنا لمادّةٍ لا يسمّيها الملحق."
        ),
    )

    class Meta:
        verbose_name = "إعداد مادة"
        verbose_name_plural = "إعدادات المواد"
        constraints = [
            models.UniqueConstraint(
                fields=["subject", "class_group", "academic_year"],
                condition=models.Q(is_active=True),
                name="unique_subject_class_year",
            )
        ]
        indexes = [
            models.Index(
                fields=["school", "teacher", "academic_year"], name="idx_setup_school_teacher_year"
            ),
        ]

    def __str__(self):
        return f"{self.subject.name_ar} | {self.class_group} | {self.teacher.full_name}"

    @property
    def counts_pass_mark(self) -> bool:
        """للمادّة نهايةٌ صغرى — التصريحُ إن وُجد، وإلّا ملحقُ السياسة."""
        if self.has_pass_mark is not None:
            return self.has_pass_mark
        return default_has_pass_mark(grade_number(self.class_group.grade), self.subject.name_ar)


# ─────────────────────────────────────────────────────────────
# 2. الباقات التقييمية
# ─────────────────────────────────────────────────────────────


class AssessmentPackage(models.Model):
    """
    باقة تقييمية داخل فصل دراسي.

    وزن الباقة (weight) = نسبة مئوية من مجموع الفصل (0–100).
    مجموع أوزان باقات الفصل الواحد يجب أن = 100.

    semester_max_grade = الدرجة القصوى للفصل من المجموع السنوي:
        الفصل الأول = 40
        الفصل الثاني = 60

    أي أن درجة الطالب الفعلية في الباقة:
        = (أداء الطالب % × weight%) × semester_max_grade / 100
    """

    PACKAGE_TYPE = [
        ("P1", "الباقة الأولى — منتصف الفصل الأول"),
        ("P2", "الباقة الثانية — نهاية الفصل الأول"),
        ("P3", "الباقة الثالثة — منتصف الفصل الثاني"),
        ("P4", "الباقة الرابعة — نهاية الفصل الثاني"),
        ("AW", "أعمال مستمرة"),
    ]
    SEMESTER = [
        ("S1", "الفصل الأول  (40 درجة)"),
        ("S2", "الفصل الثاني (60 درجة)"),
    ]

    # ─── الأوزان الصحيحة حسب مواصفات وزارة التعليم القطرية ───
    #
    # النسب هي أوزان داخل الفصل (تجمع إلى 100%)، محسوبة من:
    #   نقاط الباقة من المجموع الكلي (100) ÷ درجة الفصل القصوى × 100
    #
    # الفصل الأول (semester_max=40):
    #   P1 منتصف الفصل الأول = 15% من 100 → 37.50% من 40 → 15 درجة
    #   P2 نهاية الفصل الأول  = 20% من 100 → 50.00% من 40 → 20 درجة
    #   AW أعمال مستمرة ف1   =  5% من 100 → 12.50% من 40 →  5 درجات
    #   المجموع = 100% من 40 = 40 درجة ✓
    #
    # الفصل الثاني (semester_max=60):
    #   P3 منتصف الفصل الثاني = 15% من 100 → 25.00%  من 60 → 15 درجة
    #   P4 نهاية الفصل الثاني = 40% من 100 → 66.67%  من 60 → 40 درجة
    #   AW أعمال مستمرة ف2   =  5% من 100 →  8.33%  من 60 →  5 درجات
    #   المجموع = 100% من 60 = 60 درجة ✓
    DEFAULT_WEIGHTS_S1 = {
        "P1": Decimal("37.50"),  # منتصف الفصل الأول → 15 من 40
        "P2": Decimal("50.00"),  # نهاية الفصل الأول → 20 من 40
        "P3": Decimal("0"),  # غير مستخدم في الفصل الأول
        "P4": Decimal("0"),  # غير مستخدم في الفصل الأول
        "AW": Decimal("12.50"),  # أعمال مستمرة ف1 → 5 من 40
    }
    DEFAULT_WEIGHTS_S2 = {
        "P1": Decimal("0"),  # غير مستخدم في الفصل الثاني
        "P2": Decimal("0"),  # غير مستخدم في الفصل الثاني
        "P3": Decimal("25.00"),  # منتصف الفصل الثاني → 15 من 60
        "P4": Decimal("66.67"),  # نهاية الفصل الثاني → 40 من 60
        "AW": Decimal("8.33"),  # أعمال مستمرة ف2 → 5 من 60
    }

    # درجة الفصل القصوى من المجموع السنوي
    SEMESTER_MAX = {
        "S1": Decimal("40"),
        "S2": Decimal("60"),
    }

    id = models.UUIDField(primary_key=True, default=_uuid, editable=False)
    setup = models.ForeignKey(
        SubjectClassSetup,
        on_delete=models.CASCADE,
        related_name="packages",
        verbose_name="إعداد المادّة للشعبة",
    )
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="packages", verbose_name="المدرسة"
    )
    package_type = models.CharField(max_length=2, choices=PACKAGE_TYPE, verbose_name="نوع الباقة")
    semester = models.CharField(
        max_length=2, choices=SEMESTER, default="S1", verbose_name="الفصل الدراسي"
    )
    weight = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=Decimal("25"),
        verbose_name="وزن الباقة من مجموع الفصل %",
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    semester_max_grade = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("40"),
        verbose_name="الدرجة القصوى للفصل من المجموع السنوي",
    )
    is_active = models.BooleanField(default=True, verbose_name="نشط")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإنشاء")

    class Meta:
        verbose_name = "باقة تقييم"
        verbose_name_plural = "باقات التقييم"
        constraints = [
            models.UniqueConstraint(
                fields=["setup", "package_type", "semester"],
                name="unique_package_per_setup_semester",
            )
        ]
        ordering = ["semester", "package_type"]

    def __str__(self):
        return (
            f"{self.get_package_type_display()} | "
            f"{self.setup.subject.name_ar} | {self.setup.class_group} | "
            f"{self.get_semester_display()}"
        )

    @property
    def effective_max_grade(self):
        """الدرجة الفعلية القصوى لهذه الباقة = وزنها × max الفصل / 100"""
        return (self.weight * self.semester_max_grade / Decimal("100")).quantize(Decimal("0.01"))

    @property
    def subject(self):
        return self.setup.subject

    @property
    def class_group(self):
        return self.setup.class_group


# ─────────────────────────────────────────────────────────────
# 3. التقييم الفعلي
# ─────────────────────────────────────────────────────────────


class Assessment(models.Model):
    """
    اختبار أو تقييم محدد داخل الباقة.
    الدرجة القصوى هنا هي الدرجة الخام (قد تكون 10 أو 20 أو 100).
    التحويل إلى الوزن النسبي يتم في GradeService.
    """

    ASSESSMENT_TYPE = [
        ("exam", "اختبار"),
        ("quiz", "اختبار قصير"),
        ("homework", "واجب"),
        ("project", "مشروع"),
        ("classwork", "عمل صفي"),
        ("oral", "شفهي"),
        ("practical", "عملي"),
        ("participation", "مشاركة صفية"),
        # اختبارُ الملحق للفصل الأول (4–11، م18–م20 ص20) — يُرصد في باقة P2 لمن عُذر
        # عن اختبارات الفصل الأول، ولا يدخل في درجة الباقة لغيره.
        ("makeup", "اختبار ملحق"),
    ]
    MAKEUP = "makeup"
    STATUS = [
        ("draft", "مسودة"),
        ("published", "منشور"),
        ("graded", "مصحَّح"),
        ("closed", "مغلق"),
    ]

    id = models.UUIDField(primary_key=True, default=_uuid, editable=False)
    package = models.ForeignKey(
        AssessmentPackage,
        on_delete=models.CASCADE,
        related_name="assessments",
        verbose_name="حزمة التقييم",
    )
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="assessments", verbose_name="المدرسة"
    )
    title = models.CharField(max_length=200, verbose_name="عنوان التقييم")
    assessment_type = models.CharField(
        max_length=15, choices=ASSESSMENT_TYPE, default="exam", verbose_name="نوع التقييم"
    )
    date = models.DateField(verbose_name="تاريخ التقييم", null=True, blank=True)
    max_grade = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("10"), verbose_name="الدرجة القصوى الخام"
    )
    weight_in_package = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=Decimal("100"),
        verbose_name="وزنه داخل الباقة %",
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    status = models.CharField(
        max_length=10, choices=STATUS, default="draft", db_index=True, verbose_name="الحالة"
    )
    description = models.TextField(blank=True, verbose_name="وصف / تعليمات")
    created_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_assessments",
        verbose_name="أنشأه",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإنشاء")

    class Meta:
        verbose_name = "تقييم"
        verbose_name_plural = "التقييمات"
        ordering = ["date", "package__package_type"]

    def __str__(self):
        return f"{self.title} | {self.package.setup.subject.name_ar} | {self.package.class_group}"

    @property
    def class_group(self):
        return self.package.setup.class_group

    @property
    def subject(self):
        return self.package.setup.subject


# ─────────────────────────────────────────────────────────────
# 4. درجات الطلاب
# ─────────────────────────────────────────────────────────────


#: أنواعُ العذر المقبول عن غياب الاختبار — قائمةٌ مغلقةٌ كما وردت في الدليل (04b، ص. 28، السطر 1944).
EXCUSE_TYPES = [
    ("illness", "المرض — بشهادة طبية معتمدة من الجهات الحكومية المختصة"),
    ("force_majeure", "الحوادث الطارئة والظروف القهرية التي لا يمكن دفعها"),
    ("official_mission", "المهمة الرسمية — بشهادة من جهة العمل"),
]


#: حدّ ملاحظة الدرجة؛ العمود نصٌّ مشفَّر فلا تفرضه القاعدة، والخدمة تقصّ إليه.
GRADE_NOTE_MAX = 200


class StudentAssessmentGrade(models.Model):
    """درجة طالب في تقييم خام"""

    objects = AssessmentGradeQuerySet.as_manager()

    id = models.UUIDField(primary_key=True, default=_uuid, editable=False)
    assessment = models.ForeignKey(
        Assessment, on_delete=models.CASCADE, related_name="grades", verbose_name="التقييم"
    )
    student = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="assessment_grades",
        verbose_name="الطالب",
    )
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="student_grades", verbose_name="المدرسة"
    )
    grade = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="الدرجة الخام",
        validators=[MinValueValidator(0)],
    )
    is_absent = models.BooleanField(default=False, verbose_name="غائب")
    is_excused = models.BooleanField(default=False, verbose_name="معذور")
    # قرارُ العذر (D-402م): من قرّر ومتى وبأيّ نوعٍ من القائمة المغلقة (04b السطر 1944) وبأيّ مرجع.
    # حقولٌ فارغةٌ لمن ثبت عذرُه قبل هذا القرار؛ لا تُملأ بأثرٍ رجعيّ.
    excuse_type = models.CharField(
        max_length=20, blank=True, default="", choices=EXCUSE_TYPES, verbose_name="نوع العذر"
    )
    # [W-20261001-012] مشفَّر at-rest (قرار المالك 2026-10-20): قد يقترن بنوع «مرض» فهو بيانٌ صحّيّ عن قاصر؛
    # لا بحثَ ولا تصفيةَ عليه، والحدُّ 200 حرف يُفرض في الخدمة.
    excuse_reference = EncryptedTextField(
        max_length=200, blank=True, default="", verbose_name="مرجع العذر (رقم الشهادة أو جهتها)"
    )
    # تاريخُ تقديم الطالب أو وليّه إثباتَ العذر (D-403م): يُقاس به آخرُ موعد؛ فارغٌ لما قُبل قبل المهلة
    # فلا يُرفض بأثرٍ رجعيّ.
    excuse_submitted_on = models.DateField(null=True, blank=True, verbose_name="تاريخ تقديم العذر")
    excuse_decided_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="excuses_decided",
        verbose_name="قرّر العذر",
    )
    excuse_decided_at = models.DateTimeField(null=True, blank=True, verbose_name="وقت قرار العذر")
    notes = EncryptedTextField(max_length=GRADE_NOTE_MAX, blank=True, verbose_name="ملاحظة")
    entered_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        related_name="entered_grades",
        verbose_name="رصده",
    )
    entered_at = models.DateTimeField(auto_now=True, verbose_name="وقت الرصد")

    class Meta:
        verbose_name = "درجة طالب"
        verbose_name_plural = "درجات الطلاب"
        constraints = [
            models.UniqueConstraint(
                fields=["assessment", "student"], name="unique_grade_per_student_assessment"
            )
        ]
        indexes = [
            models.Index(fields=["student", "school"]),
            models.Index(fields=["assessment", "school"]),
        ]

    def __str__(self):
        g = self.grade if self.grade is not None else "—"
        return f"{self.student.full_name} | {self.assessment.title} | {g}"

    @property
    def grade_pct(self):
        """تحويل الدرجة الخام إلى نسبة % من الـ max"""
        if self.grade is None or self.assessment.max_grade == 0:
            return None
        return round(float(self.grade) / float(self.assessment.max_grade) * 100, 2)

    @property
    def status_label(self):
        if self.is_absent:
            return "غائب"
        if self.is_excused:
            return "معذور"
        if self.grade is None:
            return "لم تُدخَل"
        return str(self.grade)


# ─────────────────────────────────────────────────────────────
# 5. نتيجة الطالب في المادة — لكل فصل
# ─────────────────────────────────────────────────────────────


class StudentSubjectResult(models.Model):
    """
    درجة الطالب في مادة لفصل واحد — مخزونة من حساب الباقات.

    total = الدرجة الفعلية من مجموع الفصل:
        الفصل الأول: total ∈ [0, 40]
        الفصل الثاني: total ∈ [0, 60]

    لا يوجد نجاح/رسوب هنا — النجاح يُحسب في AnnualSubjectResult.
    """

    objects = SubjectResultQuerySet.as_manager()

    id = models.UUIDField(primary_key=True, default=_uuid, editable=False)
    student = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name="subject_results", verbose_name="الطالب"
    )
    setup = models.ForeignKey(
        SubjectClassSetup,
        on_delete=models.CASCADE,
        related_name="student_results",
        verbose_name="إعداد المادّة للشعبة",
    )
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="subject_results", verbose_name="المدرسة"
    )
    semester = models.CharField(
        max_length=2, choices=AssessmentPackage.SEMESTER, default="S1", verbose_name="الفصل الدراسي"
    )

    # درجة كل باقة من مجموع الفصل (ليس نسبة مئوية)
    p1_score = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="درجة P1 — منتصف ف1"
    )
    p2_score = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="درجة P2 — نهاية ف1"
    )
    p3_score = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="درجة P3 — منتصف ف2"
    )
    p4_score = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="درجة P4 — نهاية ف2"
    )
    p_aw_score = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="درجة الأعمال المستمرة"
    )
    total = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="مجموع الفصل"
    )
    semester_max = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("40"), verbose_name="الدرجة القصوى للفصل"
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name="تاريخ التعديل")

    class Meta:
        verbose_name = "نتيجة فصل"
        verbose_name_plural = "نتائج الفصول"
        constraints = [
            models.UniqueConstraint(
                fields=["student", "setup", "semester"],
                name="unique_result_per_student_setup_semester",
            )
        ]
        indexes = [
            models.Index(fields=["student", "school", "semester"]),
            models.Index(fields=["setup", "semester"]),
        ]

    def __str__(self):
        return (
            f"{self.student.full_name} | {self.setup.subject.name_ar} | "
            f"{self.get_semester_display()} | {self.total or '—'}/{self.semester_max}"
        )

    @property
    def subject(self):
        return self.setup.subject

    @property
    def class_group(self):
        return self.setup.class_group

    @property
    def total_pct(self):
        """النسبة المئوية من مجموع الفصل"""
        if self.total is None or self.semester_max == 0:
            return None
        return round(float(self.total) / float(self.semester_max) * 100, 1)


# ─────────────────────────────────────────────────────────────
# 6. النتيجة السنوية للطالب في المادة ← الجديد
# ─────────────────────────────────────────────────────────────


class AnnualSubjectResult(models.Model):
    """
    النتيجة السنوية النهائية للطالب في مادة.

    annual_total = s1_total + s2_total
    النجاح: annual_total >= 50 من 100
    """

    objects = AnnualResultQuerySet.as_manager()

    #: الحالةُ والموقفُ من الحكم الواحد `core.domain.grades.judge_student` — تُخزَّن هنا
    #: ويقرؤها كلُّ مستهلك، ولا يحكم أحدٌ بحكمٍ موازٍ. (مرحلةُ التوسيع: لا كاتبَ ولا قارئَ بعد.)
    STATUS = list(RESULT_STATUS_CHOICES)

    id = models.UUIDField(primary_key=True, default=_uuid, editable=False)
    student = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name="annual_results", verbose_name="الطالب"
    )
    setup = models.ForeignKey(
        SubjectClassSetup,
        on_delete=models.CASCADE,
        related_name="annual_results",
        verbose_name="إعداد المادّة للشعبة",
    )
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="annual_results", verbose_name="المدرسة"
    )
    academic_year = models.CharField(
        max_length=9, default=default_academic_year, verbose_name="العام الدراسي"
    )

    # مجاميع الفصلين (من نتائجهما المحسوبة)
    s1_total = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="مجموع الفصل الأول (من 40)",
    )
    s2_total = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="مجموع الفصل الثاني (من 60)",
    )
    annual_total = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="المجموع السنوي (من 100)",
    )
    pass_grade = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("50"), verbose_name="درجة النجاح"
    )
    status = models.CharField(
        max_length=12, choices=STATUS, default="incomplete", db_index=True, verbose_name="الحالة"
    )
    #: موقفُ الطالب في موادّه كلِّها — واحدٌ في كلّ صفوفه (القواعدُ العابرة: م13، م23، م29، م50).
    standing = models.CharField(
        max_length=12,
        choices=STANDING_CHOICES,
        default="incomplete",
        db_default="incomplete",
        db_index=True,
        verbose_name="الموقف",
    )
    #: الكلمةُ مكانَ المجموع (م30): غائب/معذور/محروم.
    mark = models.CharField(
        max_length=10,
        choices=MARK_CHOICES,
        blank=True,
        default="",
        db_default="",
        verbose_name="بدل المجموع",
    )
    #: موضعُ الحكم من السياسة («م27»، «م50 القاعدة الثالثة» …).
    article = models.CharField(
        max_length=40, blank=True, default="", db_default="", verbose_name="المادّة من السياسة"
    )
    #: تنبيهٌ للمراجعة لا حكم (م50-الأولى «في أية مادة»، وبنيةٌ خارج القرار …) — من
    #: `SubjectVerdict.review`، وقد تتراكم عدّةُ تنبيهاتٍ بفاصل «؛» لمادّةٍ واحدة (`_add_review`).
    #: كان 300 يقصّ تنبيهاتٍ مركَّبةً وسط الجملة (جولة 8)؛ 500 تتّسع لثلاثة تنبيهاتٍ نمطيّة.
    review = models.CharField(
        max_length=500, blank=True, default="", db_default="", verbose_name="تنبيه للمراجعة"
    )
    # ── مدخلاتُ الدور الثاني — وقائعُ تُرصد لا تُحسب، وإعادةُ الحساب لا تمسّها ──
    second_round_score = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name="درجة الدور الثاني",
    )
    second_round_absent = models.BooleanField(
        default=False, db_default=False, verbose_name="غائب في الدور الثاني"
    )
    #: قصوى اختبار الدور الثاني لهذه المادّة — من الحكم (م14، م25، م26؛ 12: م13، م16) لا مُدخَل:
    #: المعذورُ عن نهاية الثاني وحدَها يُختبر في منهاجها من درجتها (40)، وغيرُه من مئة.
    second_round_max = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="قصوى اختبار الدور الثاني",
    )
    #: إصدارُ قواعد الحكم الذي كُتب به الصفّ (`VERDICT_RULESET` في `core/domain/grades.py`).
    #: 0 = ما قبل الحكم الواحد؛ والافتراضُ يبقى 0 حتّى يوصل الطلبُ الذي يحسب بالحكم الجديد
    #: فيرفعه — فلا يُدَّعى إصدارٌ لم يُطبَّق.
    ruleset = models.PositiveSmallIntegerField(
        default=0, db_default=0, verbose_name="إصدار قواعد الحكم"
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name="تاريخ التعديل")

    class Meta:
        verbose_name = "نتيجة سنوية"
        verbose_name_plural = "النتائج السنوية"
        constraints = [
            models.UniqueConstraint(
                fields=["student", "setup", "academic_year"], name="unique_annual_result"
            )
        ]
        indexes = [
            models.Index(fields=["student", "school", "academic_year"]),
            models.Index(fields=["status", "school", "academic_year"]),
        ]

    def __str__(self):
        return (
            f"{self.student.full_name} | {self.setup.subject.name_ar} | "
            f"{self.academic_year} | {self.annual_total or '—'}/100"
        )

    @property
    def subject(self):
        return self.setup.subject

    @property
    def class_group(self):
        return self.setup.class_group

    @property
    def letter_grade(self):
        return letter_of(self.annual_total)


class ExamDeprivation(models.Model):
    """قرارُ فريق إدارة سلوك الطلبة في أهليّة طالبٍ لاختبار — لا عدّادُ أيّام.

    الدليل التنظيمي لسياسة إدارة سلوك الطلبة 2026، 3.4.1.2 (`08_conduct_policy_2026.md`
    :107–137): «اجتماع فريق إدارة سلوك الطلبة ← قرار عدم أهلية دخول اختبار»، و«يجتمع
    الفريق … قبل اختبارات نهاية الفصل الدراسي الأول … لدراسة حالة كل طالب واتخاذ القرار
    المناسب». فبلوغُ العتبة في سجلّ الحضور تنبيهٌ، والحكمُ (`judge_student`) لا يقرأ إلّا
    قراراً مسجَّلاً هنا: `deprived=True` حرمان، و`False` قرارٌ بعدم الحرمان (قُبل العذر).
    """

    id = models.UUIDField(primary_key=True, default=_uuid, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="exam_deprivations", verbose_name="المدرسة"
    )
    student = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="exam_deprivations",
        verbose_name="الطالب",
    )
    academic_year = models.CharField(
        max_length=9, default=default_academic_year, verbose_name="العام الدراسي"
    )
    gate = models.CharField(max_length=12, choices=GATE_CHOICES, verbose_name="الاختبار")
    deprived = models.BooleanField(default=True, verbose_name="محروم")
    decided_on = models.DateField(verbose_name="تاريخ القرار")
    decided_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="سجّله",
    )
    note = EncryptedTextField(max_length=300, blank=True, verbose_name="ملاحظة")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإنشاء")

    class Meta:
        verbose_name = "قرار أهليّة اختبار"
        verbose_name_plural = "قرارات أهليّة الاختبارات"
        constraints = [
            models.UniqueConstraint(
                fields=["student", "academic_year", "gate"], name="unique_exam_deprivation"
            )
        ]

    def __str__(self) -> str:
        return f"{self.student.full_name} | {self.get_gate_display()} | {self.academic_year}"


class ExamMisconduct(models.Model):
    """واقعةُ انضباطٍ في لجان الاختبارات **بقرار** — «غش» في مادّة، أو «ملغي» في كلّ الموادّ.

    4–11 «انضباط الطلبة في لجان الاختبارات» م42–م49 (ص30–31)، والثاني عشر م30–م37 (ص17–18)،
    وقرار 30/2018. والواقعةُ تُسجَّل بمحضر (م47: «يُحرر محضر ضبط داخل لجنة الاختبار»)؛ والحكمُ
    (`judge_student`) لا يقرأ إلّا ما سُجّل هنا: الغشُّ في اختبارٍ من مادّة (`setup` و`exam`)،
    والإلغاءُ بسنده (`basis`) لكلّ موادّ العام. ويُكتب ويُحذف عبر `ExamDecisionService` وحدَه
    (سجلُّ المراجعة وإعادةُ الحكم).
    """

    KIND_CHEATING = "cheating"
    KIND_CANCELLED = "cancelled"
    KIND_CHOICES = (
        (KIND_CHEATING, "غش في اختبار مادة"),
        (KIND_CANCELLED, "ملغي — كل المواد"),
    )

    id = models.UUIDField(primary_key=True, default=_uuid, editable=False)
    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="exam_misconducts", verbose_name="المدرسة"
    )
    student = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name="exam_misconducts", verbose_name="الطالب"
    )
    academic_year = models.CharField(
        max_length=9, default=default_academic_year, verbose_name="العام الدراسي"
    )
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, verbose_name="الواقعة")
    setup = models.ForeignKey(
        SubjectClassSetup,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="misconducts",
        verbose_name="المادة (للغش)",
    )
    exam = models.CharField(
        max_length=12, choices=MISCONDUCT_EXAM_CHOICES, blank=True, verbose_name="الاختبار (للغش)"
    )
    basis = models.CharField(
        max_length=10, choices=CANCEL_BASIS_CHOICES, blank=True, verbose_name="السند (للإلغاء)"
    )
    report_ref = models.CharField(max_length=60, blank=True, verbose_name="رقم المحضر")
    decided_on = models.DateField(verbose_name="تاريخ القرار")
    decided_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="سجّله",
    )
    note = EncryptedTextField(max_length=300, blank=True, verbose_name="ملاحظة")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإنشاء")

    class Meta:
        verbose_name = "واقعة انضباط اختبار"
        verbose_name_plural = "وقائع انضباط الاختبارات"
        constraints = [
            models.UniqueConstraint(
                fields=["student", "setup", "exam"],
                condition=models.Q(kind="cheating"),
                name="unique_exam_cheating",
            ),
            models.UniqueConstraint(
                fields=["student", "academic_year"],
                condition=models.Q(kind="cancelled"),
                name="unique_exam_cancelled",
            ),
            models.CheckConstraint(  # type: ignore[call-arg]  # Django 5.1+: condition
                condition=(
                    models.Q(kind="cheating", setup__isnull=False, basis="") & ~models.Q(exam="")
                )
                | (models.Q(kind="cancelled", setup__isnull=True, exam="") & ~models.Q(basis="")),
                name="exam_misconduct_shape",
            ),
        ]

    def clean(self) -> None:
        from django.core.exceptions import ValidationError

        errors: dict[str, str] = {}
        if self.kind == self.KIND_CHEATING:
            setup = self.setup
            if setup is None:
                errors["setup"] = "الغشُّ في اختبار مادّةٍ بعينها."
            elif setup.academic_year != self.academic_year:
                errors["setup"] = "إعدادُ المادّة من عامٍ آخر."
            if not self.exam:
                errors["exam"] = "أيُّ اختبار؟"
            if self.basis:
                errors["basis"] = "السندُ للإلغاء وحدَه."
        elif self.kind == self.KIND_CANCELLED:
            if not self.basis:
                errors["basis"] = "سندُ الإلغاء (م45/م46، 12: م32/م34، أو قرار 30/2018)."
            if self.setup_id is not None:
                errors["setup"] = "الإلغاءُ في كلّ الموادّ — بلا مادّة."
            if self.exam:
                errors["exam"] = "الإلغاءُ في كلّ الموادّ — بلا اختبار."
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        setup = self.setup
        what = str(setup.subject) if setup is not None else "كل المواد"
        return (
            f"{self.student.full_name} | {self.get_kind_display()} | {what} | {self.academic_year}"
        )
