import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

CATEGORY_CHOICES = [
    ("teaching", "تدريس"),
    ("leadership", "قيادة وتنسيق"),
    ("supervision", "إشراف"),
    ("support", "دعم وخدمات"),
]


def _id():
    return models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)


def _school(related_name):
    return models.ForeignKey(
        on_delete=django.db.models.deletion.PROTECT,
        related_name=related_name,
        to="core.school",
        verbose_name="المدرسة",
    )


def _category():
    return models.CharField(
        blank=True, choices=CATEGORY_CHOICES, default="", max_length=20, verbose_name="الفئة"
    )


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("core", "0094_wing_drop_supervisor_column"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PulseQuestion",
            fields=[
                ("id", _id()),
                ("week_start", models.DateField(verbose_name="أحدُ الأسبوع")),
                ("category", _category()),
                ("text", models.CharField(max_length=200, verbose_name="نص السؤال")),
                ("is_active", models.BooleanField(default=True, verbose_name="فعّال")),
                ("school", _school("pulse_questions")),
            ],
        ),
        migrations.CreateModel(
            name="PulseConsent",
            fields=[
                ("id", _id()),
                ("remind", models.BooleanField(default=False, verbose_name="ذكّرني")),
                (
                    "disclosure_version",
                    models.CharField(max_length=40, verbose_name="نسخة الإفصاح"),
                ),
                ("consented_at", models.DateTimeField(verbose_name="وقت الموافقة")),
                (
                    "withdrawn_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="وقت السحب"),
                ),
                ("school", _school("pulse_consents")),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="pulse_consents",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="المستخدم",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="PulseWeeklyMark",
            fields=[
                ("id", _id()),
                ("week_start", models.DateField(verbose_name="أحدُ الأسبوع")),
                ("fingerprint", models.CharField(max_length=64, verbose_name="البصمة")),
                ("school", _school("pulse_marks")),
            ],
        ),
        migrations.CreateModel(
            name="PulseAnswer",
            fields=[
                ("id", _id()),
                ("week_start", models.DateField(verbose_name="أحدُ الأسبوع")),
                ("category", _category()),
                ("score", models.PositiveSmallIntegerField(verbose_name="الدرجة")),
                (
                    "note",
                    models.CharField(
                        blank=True, default="", max_length=200, verbose_name="الملاحظة"
                    ),
                ),
                (
                    "question",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="answers",
                        to="pulse.pulsequestion",
                        verbose_name="السؤال",
                    ),
                ),
                ("school", _school("pulse_answers")),
            ],
        ),
        migrations.AddConstraint(
            model_name="pulseconsent",
            constraint=models.UniqueConstraint(
                condition=models.Q(("withdrawn_at__isnull", True)),
                fields=("school", "user"),
                name="pulse_one_active_consent",
            ),
        ),
        migrations.AddConstraint(
            model_name="pulseweeklymark",
            constraint=models.UniqueConstraint(
                fields=("school", "week_start", "fingerprint"), name="pulse_one_mark_per_week"
            ),
        ),
        migrations.AddConstraint(
            model_name="pulseanswer",
            constraint=models.CheckConstraint(
                condition=models.Q(("score__gte", 1), ("score__lte", 5)),
                name="pulse_answer_score_1_5",
            ),
        ),
    ]
