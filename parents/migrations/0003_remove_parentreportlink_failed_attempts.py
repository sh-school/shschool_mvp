"""حذفُ عدّاد المحاولات الخاطئة: الرابطُ صار يُفتح مباشرةً بلا تحقّقٍ بالأرقام (W-20261129-002)."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("parents", "0002_rls_parent_reports"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="parentreportlink",
            name="failed_attempts",
        ),
    ]
