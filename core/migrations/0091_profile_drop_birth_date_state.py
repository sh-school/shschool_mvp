"""N-076 تقليص (1 من 2): Profile يكفّ عن `birth_date` في حالة Django والعمودُ باقٍ في القاعدة.

حارسةٌ تؤدّي عمل التحقّق القديم (المشفَّر يُفكّ ويساوي القديم) فتوقف الهجرة إن وُجد صفٌّ فارغ المشفَّر
أو تالفه أو مخالفه؛ ثمّ إزالةُ الحقل من الحالة بلا SQL. حذفُ العمود نفسه طلبٌ لاحق بأمر المالك.
"""

from datetime import date
from typing import Any

from django.db import migrations


def verify_encrypted_matches_legacy(apps: Any, schema_editor: Any) -> None:
    """يوقف الهجرة إن اختلف المشفَّر عن القديم؛ الرسالةُ أعدادٌ وحدها بلا قيمٍ ولا معرّفات."""
    profile = apps.get_model("core", "Profile")
    missing = corrupt = mismatched = 0
    for legacy, encrypted in (
        profile.objects.filter(birth_date__isnull=False)
        .values_list("birth_date", "birth_date_encrypted")
        .iterator()
    ):
        if not encrypted:
            missing += 1
            continue
        try:
            value = date.fromisoformat(encrypted)
        except ValueError:
            corrupt += 1
            continue
        if value != legacy:
            mismatched += 1
    if missing or corrupt or mismatched:
        raise RuntimeError(
            "تاريخ الميلاد المشفَّر لا يطابق القديم: "
            f"فارغ={missing} تالف={corrupt} مخالف={mismatched}"
        )


class Migration(migrations.Migration):
    dependencies = [("core", "0090_wing_supervisor_to_assignments")]

    operations = [
        migrations.RunPython(verify_encrypted_matches_legacy, migrations.RunPython.noop),
        migrations.SeparateDatabaseAndState(
            state_operations=[migrations.RemoveField(model_name="profile", name="birth_date")],
            database_operations=[],
        ),
    ]
