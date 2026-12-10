"""جدولا «إجراءات الخطة» وعزلُ صفوفهما — هجرةُ توسيعٍ بجداولَ جديدةٍ فقط (W-20261210-001).

السياسةُ بنمط 0030 حرفيًّا؛ وشرطُ `WITH CHECK` الزائد أنّ الأمَّ من المدرسة نفسها
(الإجراءُ مع خطته، والشهرُ مع إجرائه) لأنّ المفاتيحَ الأجنبيّة تُفحص خارج RLS.
"""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

CURRENT = "public.app_rls_school()"
ACTION = "quality_schoolplanaction"
MONTH = "quality_schoolplanactionmonth"
PLAN = "quality_schoolplan"

ACTION_USING = f"{ACTION}.school_id = {CURRENT}"
ACTION_CHECK = f"""{ACTION_USING} AND EXISTS (
        SELECT 1 FROM public.{PLAN} AS p
        WHERE p.id = {ACTION}.plan_id AND p.school_id = {ACTION}.school_id
    )"""  # noqa: S608 — أسماءُ جداولَ ثابتةٌ في الملفّ لا مُدخَل
MONTH_USING = f"{MONTH}.school_id = {CURRENT}"
MONTH_CHECK = f"""{MONTH_USING} AND EXISTS (
        SELECT 1 FROM public.{ACTION} AS a
        WHERE a.id = {MONTH}.action_id AND a.school_id = {MONTH}.school_id
    )"""  # noqa: S608

STATUS = [("", "لم يُسجَّل"), ("done", "تم"), ("not_done", "لم يتم"), ("ongoing", "مستمر")]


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


def _school_fk():
    return (
        "school",
        models.ForeignKey(
            on_delete=django.db.models.deletion.CASCADE,
            related_name="+",
            to="core.school",
            verbose_name="المدرسة",
        ),
    )


class Migration(migrations.Migration):
    dependencies = [
        ("quality", "0031_ministry_followups"),
        ("core", "0037_rls_tenant_identity_from_db_role"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SchoolPlanAction",
            fields=[
                *_base_fields(),
                ("goal_seq", models.CharField(blank=True, max_length=10, verbose_name="م")),
                ("goal_text", models.TextField(verbose_name="الهدف")),
                ("number", models.CharField(max_length=20, verbose_name="رقم الإجراء")),
                ("text", models.TextField(verbose_name="الإجراء")),
                ("executor_text", models.CharField(max_length=200, verbose_name="المنفذ")),
                ("timing_text", models.CharField(max_length=200, verbose_name="توقيت التنفيذ")),
                ("indicator_text", models.TextField(blank=True, verbose_name="مؤشر التنفيذ")),
                ("row_order", models.PositiveIntegerField(verbose_name="ترتيب الصف")),
                _school_fk(),
                (
                    "plan",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="action_rows",
                        to="quality.schoolplan",
                        verbose_name="الخطة",
                    ),
                ),
                (
                    "executor_user",
                    _user_fk("school_plan_actions", "الموظف المنفّذ"),
                ),
            ],
            options={
                "verbose_name": "إجراء خطة",
                "verbose_name_plural": "إجراءات الخطط",
                "ordering": ["row_order"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("plan", "number"), name="uniq_schplan_action_number"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="SchoolPlanActionMonth",
            fields=[
                *_base_fields(),
                ("month", models.DateField(verbose_name="الشهر")),
                (
                    "status",
                    models.CharField(
                        blank=True,
                        choices=STATUS,
                        default="",
                        max_length=10,
                        verbose_name="الحالة",
                    ),
                ),
                ("note", models.CharField(blank=True, max_length=300, verbose_name="ملاحظة")),
                _school_fk(),
                (
                    "action",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="months",
                        to="quality.schoolplanaction",
                        verbose_name="الإجراء",
                    ),
                ),
            ],
            options={
                "verbose_name": "شهر إجراء",
                "verbose_name_plural": "أشهر الإجراءات",
                "ordering": ["month"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("action", "month"), name="uniq_schplan_action_month"
                    )
                ],
            },
        ),
        migrations.RunSQL(
            sql=_enable(ACTION, ACTION_USING, ACTION_CHECK), reverse_sql=_disable(ACTION)
        ),
        migrations.RunSQL(
            sql=_enable(MONTH, MONTH_USING, MONTH_CHECK), reverse_sql=_disable(MONTH)
        ),
    ]
