"""جداولُ «متابعات الوزارة» الثلاثةُ وعزلُ صفوفها — هجرةُ توسيعٍ (W-20261204-005).

الجداولُ تحمل `school_id` فالسياسةُ مباشرة، و`WITH CHECK` للمرفق والتوصية يشترط أنّ المتابعةَ
الأمَّ من المدرسة نفسِها، لأنّ المفاتيحَ الأجنبيّة تُفحص خارج RLS.
"""

import uuid

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

import core.academic_calendar

CURRENT = "public.app_rls_school()"
FOLLOWUP = "quality_ministryfollowup"
ATTACHMENT = "quality_ministryfollowupattachment"
RECOMMENDATION = "quality_ministryrecommendation"

ENTITIES = [
    ("school_admin_support", "قسم دعم الإدارة المدرسية"),
    ("educational_supervision", "إدارة التوجيه التربوي"),
    ("e_learning", "إدارة التعليم الإلكتروني"),
    ("special_education", "إدارة التربية الخاصة"),
    ("health_safety", "إدارة الصحة والسلامة"),
    ("early_education", "إدارة التعليم المبكر"),
    ("activities", "قسم الأنشطة"),
    ("student_protection", "قسم حماية ورعاية الطالب"),
    ("learning_resources", "قسم مصادر التعلم"),
    ("information_systems", "قسم نظم المعلومات"),
]
SUBJECTS = [
    ("islamic", "التربية الإسلامية"),
    ("arabic", "اللغة العربية"),
    ("english", "اللغة الإنجليزية"),
    ("math", "الرياضيات"),
    ("prep_science", "العلوم الإعدادي"),
    ("physics", "الفيزياء"),
    ("biology", "الأحياء"),
    ("chemistry", "الكيمياء"),
    ("social_studies", "الدراسات الاجتماعية"),
    ("computing_it", "الحوسبة وتكنولوجيا المعلومات"),
    ("visual_arts", "الفنون البصرية"),
    ("physical_education", "التربية البدنية"),
]
TYPES = [
    ("field_visit", "زيارة ميدانية"),
    ("meeting", "اجتماع"),
    ("remote", "متابعة عن بُعد"),
]
STATUS = [("open", "مفتوحة"), ("in_progress", "قيد التنفيذ"), ("done", "منفّذة")]


def _using(table):
    return f"{table}.school_id = {CURRENT}"


def _child_check(table):
    return f"""{_using(table)} AND EXISTS (
        SELECT 1 FROM public.{FOLLOWUP} AS f
        WHERE f.id = {table}.followup_id AND f.school_id = {table}.school_id
    )"""  # noqa: S608 — أسماءُ جداولَ ثابتةٌ في الملفّ لا مُدخَل


def _rls(table, check):
    return migrations.RunSQL(
        sql=f"""
ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS school_isolation ON public.{table};

CREATE POLICY school_isolation ON public.{table}
    USING ({_using(table)})
    WITH CHECK ({check});
""",
        reverse_sql=f"""
DROP POLICY IF EXISTS school_isolation ON public.{table};
ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY;
""",
    )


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


def _school_fk(related_name):
    return models.ForeignKey(
        on_delete=django.db.models.deletion.CASCADE,
        related_name=related_name,
        to="core.school",
        verbose_name="المدرسة",
    )


def _followup_fk(related_name):
    return models.ForeignKey(
        on_delete=django.db.models.deletion.CASCADE,
        related_name=related_name,
        to="quality.ministryfollowup",
        verbose_name="المتابعة",
    )


class Migration(migrations.Migration):
    dependencies = [
        ("quality", "0030_school_plans"),
        ("core", "0037_rls_tenant_identity_from_db_role"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="MinistryFollowUp",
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
                    "entity_code",
                    models.CharField(choices=ENTITIES, max_length=40, verbose_name="الجهة"),
                ),
                (
                    "subject_code",
                    models.CharField(
                        blank=True, choices=SUBJECTS, max_length=30, verbose_name="المادة"
                    ),
                ),
                ("follow_date", models.DateField(verbose_name="تاريخ المتابعة")),
                (
                    "follow_type",
                    models.CharField(choices=TYPES, max_length=15, verbose_name="نوع المتابعة"),
                ),
                ("visitor_name", models.CharField(max_length=120, verbose_name="اسم الزائر")),
                (
                    "visitor_title",
                    models.CharField(blank=True, max_length=120, verbose_name="صفة الزائر"),
                ),
                ("topic", models.CharField(max_length=200, verbose_name="الموضوع")),
                ("notes_summary", models.TextField(blank=True, verbose_name="ملخّص الملاحظات")),
                ("school", _school_fk("ministry_followups")),
                ("recorder", _user_fk("ministry_followups_recorded", "المسجِّل")),
            ],
            options={
                "verbose_name": "متابعة وزارية",
                "verbose_name_plural": "متابعات الوزارة",
                "ordering": ["-follow_date", "-created_at"],
                "indexes": [
                    models.Index(fields=["school", "academic_year"], name="minfu_year_idx")
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("entity_code", "educational_supervision"),
                                models.Q(("subject_code", ""), _negated=True),
                            ),
                            models.Q(
                                models.Q(("entity_code", "educational_supervision"), _negated=True),
                                ("subject_code", ""),
                            ),
                            _connector="OR",
                        ),
                        name="minfu_subject_only_for_supervision",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="MinistryFollowUpAttachment",
            fields=[
                *_base_fields(),
                (
                    "file",
                    models.FileField(upload_to="ministry_followups/%Y/%m/", verbose_name="الملف"),
                ),
                (
                    "uploaded_at",
                    models.DateTimeField(
                        default=django.utils.timezone.now, verbose_name="وقت الرفع"
                    ),
                ),
                ("school", _school_fk("+")),
                ("followup", _followup_fk("attachments")),
                ("uploader", _user_fk("ministry_followup_files", "الرافع")),
            ],
            options={
                "verbose_name": "مرفق متابعة وزارية",
                "verbose_name_plural": "مرفقات المتابعات الوزارية",
                "ordering": ["uploaded_at"],
            },
        ),
        migrations.CreateModel(
            name="MinistryRecommendation",
            fields=[
                *_base_fields(),
                ("text", models.TextField(verbose_name="نص التوصية")),
                ("due_date", models.DateField(verbose_name="الموعد")),
                (
                    "status",
                    models.CharField(
                        choices=STATUS, default="open", max_length=15, verbose_name="الحالة"
                    ),
                ),
                ("execution_note", models.TextField(blank=True, verbose_name="ملاحظة التنفيذ")),
                (
                    "evidence",
                    models.FileField(
                        blank=True,
                        upload_to="ministry_followups/%Y/%m/",
                        verbose_name="دليل التنفيذ",
                    ),
                ),
                (
                    "closed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="وقت الإغلاق"),
                ),
                ("school", _school_fk("+")),
                ("followup", _followup_fk("recommendations")),
                (
                    "assignee",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="ministry_recommendations",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="المسؤول",
                    ),
                ),
                ("closed_by", _user_fk("ministry_recommendations_closed", "من أغلق")),
            ],
            options={
                "verbose_name": "توصية وزارية",
                "verbose_name_plural": "التوصيات الوزارية",
                "ordering": ["due_date", "created_at"],
                "indexes": [
                    models.Index(fields=["school", "assignee"], name="minrec_assignee_idx")
                ],
            },
        ),
        _rls(FOLLOWUP, _using(FOLLOWUP)),
        _rls(ATTACHMENT, _child_check(ATTACHMENT)),
        _rls(RECOMMENDATION, _child_check(RECOMMENDATION)),
    ]
