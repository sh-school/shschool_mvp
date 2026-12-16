"""W-20261216-006 (U-12، البطاقة 4): تشفير ملاحظتَي إجراء الغياب وتواصل وليّ الأمر.

الأمامُ تغييرُ نوع العمود وحدَه؛ يُشفَّر الموجودُ بأمر `encrypt_excuse_texts --apply` في ما قبل
النشر فيطبع السجلُّ عددَ ما شُفّر. والتراجعُ يفكّ التشفير بسطرٍ خام ويقصّ إلى 200 (كان CharField).
"""

from django.db import migrations

import core.fields

#: (النموذج، الحقل، قصُّ التراجع) — الحقلان.
_COLUMNS = (
    ("AbsenceActionLog", "note", 200),
    ("GuardianContact", "note", 200),
)


def decrypt_existing(apps, schema_editor):
    from core.models import decrypt_field

    for model_name, field, cut in _COLUMNS:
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
                    [decrypt_field(value or "")[:cut], pk],
                )


class Migration(migrations.Migration):
    dependencies = [
        ("operations", "0106_encrypt_attendance_excuse_notes"),
    ]

    operations = [
        migrations.AlterField(
            model_name="absenceactionlog",
            name="note",
            field=core.fields.EncryptedTextField(blank=True, max_length=200, verbose_name="ملاحظة"),
        ),
        migrations.AlterField(
            model_name="guardiancontact",
            name="note",
            field=core.fields.EncryptedTextField(blank=True, max_length=200, verbose_name="ملاحظة"),
        ),
        migrations.RunPython(migrations.RunPython.noop, decrypt_existing),
    ]
