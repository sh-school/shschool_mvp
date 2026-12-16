"""W-20261216-007 (U-12، البطاقة 5): تشفير ملاحظتَي الحرمان من الاختبار والغشّ.

الأمامُ تغييرُ نوع العمود وحدَه؛ الملءُ بأمر `encrypt_excuse_texts --apply` في ما قبل النشر.
والتراجعُ يفكّ التشفير بسطرٍ خام ويقصّ إلى 300 (كان CharField).
"""

from django.db import migrations

import core.fields

#: (النموذج، الحقل، قصُّ التراجع) — الحقلان.
_COLUMNS = (
    ("ExamDeprivation", "note", 300),
    ("ExamMisconduct", "note", 300),
)


def decrypt_existing(apps, schema_editor):
    from core.models import decrypt_field

    for model_name, field, cut in _COLUMNS:
        model = apps.get_model("assessments", model_name)
        table = schema_editor.quote_name(model._meta.db_table)
        col = schema_editor.quote_name(field)
        pk_col = schema_editor.quote_name(model._meta.pk.column)
        with schema_editor.connection.cursor() as cursor:
            cursor.execute(f"SELECT {pk_col}, {col} FROM {table} WHERE {col} <> ''")  # noqa: S608
            rows = cursor.fetchall()
            for pk, value in rows:
                cursor.execute(
                    f"UPDATE {table} SET {col} = %s WHERE {pk_col} = %s",  # noqa: S608
                    [decrypt_field(value or "")[:cut], pk],
                )


class Migration(migrations.Migration):
    dependencies = [
        ("assessments", "0021_encrypt_grade_notes"),
    ]

    operations = [
        migrations.AlterField(
            model_name="examdeprivation",
            name="note",
            field=core.fields.EncryptedTextField(blank=True, max_length=300, verbose_name="ملاحظة"),
        ),
        migrations.AlterField(
            model_name="exammisconduct",
            name="note",
            field=core.fields.EncryptedTextField(blank=True, max_length=300, verbose_name="ملاحظة"),
        ),
        migrations.RunPython(migrations.RunPython.noop, decrypt_existing),
    ]
