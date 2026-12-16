"""W-20261216-006 (U-12، البطاقة 4): تشفير ملاحظة الدرجة.

الأمامُ تغييرُ نوع العمود وحدَه (الملءُ بأمر `encrypt_excuse_texts --apply` في ما قبل النشر فلا
تطول هجرةُ جدولٍ كبير). والتراجعُ يفكّ التشفير للصفوف غير الفارغة فقط ويقصّ إلى 200.
"""

from django.db import migrations

import core.fields


def decrypt_existing(apps, schema_editor):
    from core.models import decrypt_field

    model = apps.get_model("assessments", "StudentAssessmentGrade")
    table = schema_editor.quote_name(model._meta.db_table)
    col = schema_editor.quote_name("notes")
    pk_col = schema_editor.quote_name(model._meta.pk.column)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(f"SELECT {pk_col}, {col} FROM {table} WHERE {col} <> ''")  # noqa: S608
        rows = cursor.fetchall()
        for pk, value in rows:
            cursor.execute(
                f"UPDATE {table} SET {col} = %s WHERE {pk_col} = %s",  # noqa: S608
                [decrypt_field(value or "")[:200], pk],
            )


class Migration(migrations.Migration):
    dependencies = [
        ("assessments", "0020_excuse_submitted_on"),
    ]

    operations = [
        migrations.AlterField(
            model_name="studentassessmentgrade",
            name="notes",
            field=core.fields.EncryptedTextField(blank=True, max_length=200, verbose_name="ملاحظة"),
        ),
        migrations.RunPython(migrations.RunPython.noop, decrypt_existing),
    ]
