"""W-20261216-006 (U-12، البطاقة 4): تشفير سبب الإجازة LeaveRequest.reason.

الأمامُ تغييرُ نوع العمود وحدَه؛ الملءُ بأمر `encrypt_excuse_texts --apply` في ما قبل النشر.
والتراجعُ يفكّ التشفير بلا قصّ (كان TextField).
"""

from django.db import migrations

import core.fields


def decrypt_existing(apps, schema_editor):
    from core.models import decrypt_field

    model = apps.get_model("staff_affairs", "LeaveRequest")
    table = schema_editor.quote_name(model._meta.db_table)
    col = schema_editor.quote_name("reason")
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
        ("staff_affairs", "0009_rls_employment_contract"),
    ]

    operations = [
        migrations.AlterField(
            model_name="leaverequest",
            name="reason",
            field=core.fields.EncryptedTextField(max_length=1000, verbose_name="السبب"),
        ),
        migrations.RunPython(migrations.RunPython.noop, decrypt_existing),
    ]
