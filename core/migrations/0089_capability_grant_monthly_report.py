from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0088_erasure_dual_signature"),
    ]

    operations = [
        migrations.AlterField(
            model_name="capabilitygrant",
            name="capability",
            field=models.CharField(
                choices=[
                    ("schedule.operator", "مُشغِّل الجدول"),
                    ("wings.school_wide", "حاصرُ الغياب العامّ"),
                    ("monthly_report.manage", "مسؤول التقرير الشهري"),
                ],
                db_index=True,
                max_length=60,
                verbose_name="القدرة",
            ),
        ),
    ]
