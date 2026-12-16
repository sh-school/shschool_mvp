"""W-20261216-007 (U-12، البطاقة 5): تشفير تفاصيل غياب المعلم وسبب تحويل خروج الصف إلى متابعة.

الأمامُ تغييرُ نوع العمود وحدَه؛ الملءُ بأمر `encrypt_excuse_texts --apply` في ما قبل النشر.
والتراجعُ يفكّ التشفير بسطرٍ خام بلا قصّ (كان العمودان TextField).
"""

from django.db import migrations

import core.fields

#: (النموذج، الحقل) — العمودان.
_COLUMNS = (
    ("TeacherAbsence", "reason_notes"),
    ("ClassExit", "followup_reason"),
)


def decrypt_existing(apps, schema_editor):
    from core.models import decrypt_field

    for model_name, field in _COLUMNS:
        model = apps.get_model("operations", model_name)
        table = schema_editor.quote_name(model._meta.db_table)
        col = schema_editor.quote_name(field)
        pk_col = schema_editor.quote_name(model._meta.pk.column)
        with schema_editor.connection.cursor() as cursor:
            cursor.execute(f"SELECT {pk_col}, {col} FROM {table} WHERE {col} <> ''")  # noqa: S608
            rows = cursor.fetchall()
            for pk, value in rows:
                cursor.execute(
                    f"UPDATE {table} SET {col} = %s WHERE {pk_col} = %s",  # noqa: S608
                    [decrypt_field(value or ""), pk],
                )


class Migration(migrations.Migration):
    dependencies = [
        ("operations", "0107_encrypt_followup_notes"),
    ]

    operations = [
        migrations.AlterField(
            model_name="teacherabsence",
            name="reason_notes",
            field=core.fields.EncryptedTextField(blank=True, verbose_name="تفاصيل"),
        ),
        migrations.AlterField(
            model_name="classexit",
            name="followup_reason",
            field=core.fields.EncryptedTextField(blank=True, verbose_name="سببُ التحويل إلى متابعة"),
        ),
        migrations.RunPython(migrations.RunPython.noop, decrypt_existing),
    ]
