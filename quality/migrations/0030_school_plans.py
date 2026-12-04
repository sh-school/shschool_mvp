"""جدولا سجلّ الخطط المدرسية وعزلُ صفوفهما — هجرةُ توسيعٍ (W-20261204-004).

الجدولان يحملان `school_id` فالسياسةُ مباشرة، وشرطُ `WITH CHECK` الزائد أنّ القسمَ والخطةَ الأمَّ
من المدرسة نفسِها، لأنّ المفاتيحَ الأجنبيّة تُفحص خارج RLS.
"""

import uuid

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

import core.academic_calendar

CURRENT = "public.app_rls_school()"
PLAN = "quality_schoolplan"
FILE = "quality_schoolplanfile"

PLAN_USING = f"{PLAN}.school_id = {CURRENT}"
PLAN_CHECK = f"""{PLAN_USING} AND ({PLAN}.department_id IS NULL OR EXISTS (
        SELECT 1 FROM public.core_department AS d
        WHERE d.id = {PLAN}.department_id AND d.school_id = {PLAN}.school_id
    ))"""  # noqa: S608 — أسماءُ جداولَ ثابتةٌ في الملفّ لا مُدخَل
FILE_USING = f"{FILE}.school_id = {CURRENT}"
FILE_CHECK = f"""{FILE_USING} AND EXISTS (
        SELECT 1 FROM public.{PLAN} AS p
        WHERE p.id = {FILE}.plan_id AND p.school_id = {FILE}.school_id
    )"""  # noqa: S608

CODES = [
    ("vice_academic", "خطة النائب الأكاديمي"),
    ("academic_achievement", "خطة التحصيل الأكاديمي"),
    ("educational_programs", "خطة البرامج التعليمية"),
    ("professional_development", "خطة التطوير المهني"),
    ("international_tests", "خطة الاختبارات الدولية"),
    ("learning_resources", "خطة مصادر التعلم"),
    ("academic_guidance", "خطة الإرشاد الأكاديمي"),
    ("e_learning", "خطة التعليم الإلكتروني"),
    ("scientific_research", "خطة البحث العلمي"),
    ("high_achievers", "خطة الطلاب الفائقين"),
    ("gifted", "خطة الطلاب الموهوبين"),
    ("extracurricular", "خطة الأنشطة اللاصفية"),
    ("department", "خطط الأقسام الأكاديمية"),
    ("vice_admin", "خطة النائب الإداري"),
    ("student_affairs_coordinator", "خطة منسق شؤون الطلاب"),
    ("student_affairs", "خطة شؤون الطلاب"),
    ("social_worker", "خطة الأخصائي الاجتماعي"),
    ("psychologist", "خطة الأخصائي النفسي"),
    ("canteen_supervisor", "خطة مشرف المقصف"),
    ("storekeeper", "خطة أمين المخزن"),
]
STATUS = [
    ("not_uploaded", "لم تُرفع"),
    ("uploaded", "بانتظار الاعتماد"),
    ("approved", "معتمدة"),
    ("returned", "مُعادة للتعديل"),
]


def _enable(table, using, check):
    return f"""
ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS school_isolation ON public.{table};

CREATE POLICY school_isolation ON public.{table}
    USING ({using})
    WITH CHECK ({check});
"""


def _disable(table):
    return f"""
DROP POLICY IF EXISTS school_isolation ON public.{table};
ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY;
"""


def _user_fk(related_name, label, **extra):
    options = {
        "null": True,
        "blank": True,
        "on_delete": django.db.models.deletion.SET_NULL,
        **extra,
    }
    return models.ForeignKey(
        related_name=related_name,
        to=settings.AUTH_USER_MODEL,
        verbose_name=label,
        **options,
    )


def _base_fields():
    return [
        ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الإنشاء")),
        ("updated_at", models.DateTimeField(auto_now=True, verbose_name="تاريخ التعديل")),
        ("created_by", _user_fk("%(app_label)s_%(class)s_created", "أنشأه")),
        ("updated_by", _user_fk("%(app_label)s_%(class)s_updated", "عدّله")),
        ("is_deleted", models.BooleanField(db_index=True, default=False, verbose_name="محذوف")),
        ("deleted_at", models.DateTimeField(blank=True, null=True, verbose_name="تاريخ الحذف")),
        (
            "id",
            models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
        ),
    ]


class Migration(migrations.Migration):
    dependencies = [
        ("quality", "0029_supervisor_followup_follow_type"),
        ("core", "0037_rls_tenant_identity_from_db_role"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SchoolPlan",
            fields=[
                *_base_fields(),
                (
                    "academic_year",
                    models.CharField(
                        default=core.academic_calendar.default_academic_year,
                        max_length=9,
                        verbose_name="العام الدراسي",
                    ),
                ),
                (
                    "code",
                    models.CharField(choices=CODES, max_length=40, verbose_name="رمز الخطة"),
                ),
                (
                    "status",
                    models.CharField(
                        choices=STATUS,
                        default="not_uploaded",
                        max_length=15,
                        verbose_name="الحالة",
                    ),
                ),
                (
                    "reviewed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="وقت المراجعة"),
                ),
                (
                    "return_reason",
                    models.CharField(blank=True, max_length=300, verbose_name="سبب الإعادة"),
                ),
                (
                    "school",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="school_plans",
                        to="core.school",
                        verbose_name="المدرسة",
                    ),
                ),
                (
                    "department",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="school_plans",
                        to="core.department",
                        verbose_name="القسم الأكاديمي",
                    ),
                ),
                ("owner", _user_fk("school_plans_owned", "صاحب الخطة")),
                ("reviewer", _user_fk("school_plans_reviewed", "المراجِع")),
            ],
            options={
                "verbose_name": "خطة مدرسية",
                "verbose_name_plural": "الخطط المدرسية",
                "ordering": ["academic_year", "code"],
                "indexes": [
                    models.Index(fields=["school", "academic_year"], name="schplan_year_idx")
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("department__isnull", False)),
                        fields=("school", "academic_year", "code", "department"),
                        name="uniq_schplan_department",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("department__isnull", True)),
                        fields=("school", "academic_year", "code"),
                        name="uniq_schplan_single",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("code", "department"), ("department__isnull", False)),
                            models.Q(
                                models.Q(("code", "department"), _negated=True),
                                ("department__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="schplan_department_only_for_dept_code",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SchoolPlanFile",
            fields=[
                *_base_fields(),
                ("file", models.FileField(upload_to="school_plans/%Y/%m/", verbose_name="الملف")),
                ("version", models.PositiveIntegerField(verbose_name="رقم النسخة")),
                (
                    "uploaded_at",
                    models.DateTimeField(
                        default=django.utils.timezone.now, verbose_name="وقت الرفع"
                    ),
                ),
                (
                    "is_approved",
                    models.BooleanField(default=False, verbose_name="النسخة المعتمدة"),
                ),
                (
                    "school",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="+",
                        to="core.school",
                        verbose_name="المدرسة",
                    ),
                ),
                (
                    "plan",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="files",
                        to="quality.schoolplan",
                        verbose_name="الخطة",
                    ),
                ),
                ("uploader", _user_fk("school_plan_files", "الرافع", blank=False)),
            ],
            options={
                "verbose_name": "نسخة ملف خطة",
                "verbose_name_plural": "نسخ ملفات الخطط",
                "ordering": ["-version"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("plan", "version"), name="uniq_schplan_file_version"
                    )
                ],
            },
        ),
        migrations.RunSQL(sql=_enable(PLAN, PLAN_USING, PLAN_CHECK), reverse_sql=_disable(PLAN)),
        migrations.RunSQL(sql=_enable(FILE, FILE_USING, FILE_CHECK), reverse_sql=_disable(FILE)),
    ]
