"""«نوع المتابعة» (ميدانية / عن بعد) لاستمارات 20 و40 و43 — عمودٌ فارغٌ افتراضاً."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("quality", "0028_supervisor_followup_form_code")]

    operations = [
        migrations.AddField(
            model_name="supervisorfollowup",
            name="follow_type",
            field=models.CharField(
                blank=True,
                choices=[("field", "ميدانية"), ("remote", "عن بعد")],
                db_default="",
                default="",
                max_length=10,
                verbose_name="نوع المتابعة",
            ),
        ),
    ]
