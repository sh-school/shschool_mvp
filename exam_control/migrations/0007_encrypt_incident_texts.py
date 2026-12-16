"""W-20261216-004 (U-12، البطاقة 2): تشفير الحقول النصية الخمسة في حادثة الاختبار.

توسيعٌ (الأعمدة تصير نصّاً مشفَّراً) ثمّ تقليصٌ (يُشفَّر الموجود في مكانه بلا فقد)؛
والتراجعُ يفكّ التشفير بسطرٍ خام بلا قصّ لأنّ الأعمدة TextField أصلاً.
"""

from django.db import migrations

import core.fields
from core.encryption_sweep import sweep

#: حقولُ الحادثة الخمسة.
_FIELDS = ("description", "injuries", "action_taken", "attachments", "recommendations")


def encrypt_existing(apps, schema_editor):
    """القراءةُ متسامحةٌ مع الصريح والكتابةُ تُشفّر؛ فإعادةُ التشغيل لا تُشفّر مرّتين."""
    sweep(apps.get_model("exam_control", "ExamIncident"), list(_FIELDS))


def decrypt_existing(apps, schema_editor):
    from core.models import decrypt_field

    model = apps.get_model("exam_control", "ExamIncident")
    table = schema_editor.quote_name(model._meta.db_table)
    pk_col = schema_editor.quote_name(model._meta.pk.column)
    for field in _FIELDS:
        col = schema_editor.quote_name(field)
        with schema_editor.connection.cursor() as cursor:
            cursor.execute(f"SELECT {pk_col}, {col} FROM {table}")  # noqa: S608
            rows = cursor.fetchall()
            for pk, value in rows:
                cursor.execute(
                    f"UPDATE {table} SET {col} = %s WHERE {pk_col} = %s",  # noqa: S608
                    [decrypt_field(value or ""), pk],
                )


def _alter(name, **kwargs):
    return migrations.AlterField(
        model_name="examincident", name=name, field=core.fields.EncryptedTextField(**kwargs)
    )


class Migration(migrations.Migration):
    dependencies = [
        ("exam_control", "0006_arabic_field_labels"),
    ]

    operations = [
        _alter("description", verbose_name="وصف الحادث التفصيلي"),
        _alter("injuries", blank=True, verbose_name="الإصابات والأضرار"),
        _alter("action_taken", blank=True, verbose_name="الإجراء الفوري"),
        _alter("attachments", blank=True, verbose_name="المرفقات/الشهود"),
        _alter("recommendations", blank=True, verbose_name="التوصيات"),
        migrations.RunPython(encrypt_existing, decrypt_existing),
    ]
