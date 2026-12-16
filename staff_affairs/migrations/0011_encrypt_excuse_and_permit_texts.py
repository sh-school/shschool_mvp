"""W-20261216-007 (U-12، البطاقة 5): تشفير العذر المقبول وسبب طلب الإذن وسبب رفض الإجازة.

الأمامُ تغييرُ نوع العمود وحدَه؛ يُشفَّر الموجودُ بأمر `encrypt_excuse_texts --apply` في ما قبل
النشر فيطبع السجلُّ عددَ ما شُفّر. والتراجعُ يفكّ التشفير بسطرٍ خام ويقصّ إلى حدّ العمود القديم.
"""

from django.db import migrations

import core.fields

#: (النموذج، الحقل، قصُّ التراجع) — None = بلا قصّ (كان TextField).
_COLUMNS = (
    ("StaffAttendance", "accepted_excuse", 300),
    ("PermitRequest", "reason", 500),
    ("LeaveRequest", "rejection_reason", None),
)


def decrypt_existing(apps, schema_editor):
    from core.models import decrypt_field

    for model_name, field, cut in _COLUMNS:
        model = apps.get_model("staff_affairs", model_name)
        table = schema_editor.quote_name(model._meta.db_table)
        col = schema_editor.quote_name(field)
        pk_col = schema_editor.quote_name(model._meta.pk.column)
        with schema_editor.connection.cursor() as cursor:
            cursor.execute(f"SELECT {pk_col}, {col} FROM {table} WHERE {col} <> ''")  # noqa: S608
            rows = cursor.fetchall()
            for pk, value in rows:
                plain = decrypt_field(value or "")
                cursor.execute(
                    f"UPDATE {table} SET {col} = %s WHERE {pk_col} = %s",  # noqa: S608
                    [plain if cut is None else plain[:cut], pk],
                )


class Migration(migrations.Migration):
    dependencies = [
        ("staff_affairs", "0010_encrypt_leave_reason"),
    ]

    operations = [
        migrations.AlterField(
            model_name="staffattendance",
            name="accepted_excuse",
            field=core.fields.EncryptedTextField(
                blank=True, max_length=300, verbose_name="العذر المقبول (البند 2.4)"
            ),
        ),
        migrations.AlterField(
            model_name="permitrequest",
            name="reason",
            field=core.fields.EncryptedTextField(max_length=500, verbose_name="سبب الطلب"),
        ),
        migrations.AlterField(
            model_name="leaverequest",
            name="rejection_reason",
            field=core.fields.EncryptedTextField(blank=True, verbose_name="سبب الرفض"),
        ),
        migrations.RunPython(migrations.RunPython.noop, decrypt_existing),
    ]
