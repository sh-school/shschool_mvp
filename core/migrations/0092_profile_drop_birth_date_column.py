"""N-076 تقليص (2 من 2): حذف العمود `core_profile.birth_date` من القاعدة.

الخطوة 1 (#1584، حارسة 0091) أزالت الحقل من الكود والحالة وتحقّقت على الإنتاج؛ والعمود باقٍ بلا كاتب.
هنا يُعاد الحقل إلى الحالة وحدها (العمود قائم) ثم يُحذف RemoveField العمودَ والحالة معًا،
فالحالة النهائية لا تتغيّر. والعكس يعيد العمود nullable فارغًا (التاريخ محفوظ في birth_date_encrypted).
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0091_profile_drop_birth_date_state")]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AddField(
                    model_name="profile",
                    name="birth_date",
                    field=models.DateField(blank=True, null=True, verbose_name="تاريخ الميلاد"),
                )
            ],
            database_operations=[],
        ),
        migrations.RemoveField(model_name="profile", name="birth_date"),
    ]
