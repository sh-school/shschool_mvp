"""W-20261214-001 (U-12، البطاقة 1): تشفير نصوص الأعذار الستّة في operations.

توسيعٌ (الأعمدة تصير نصّاً مشفَّراً) ثمّ تقليصٌ (يُشفَّر الموجود في مكانه بلا فقد)؛
والتراجعُ يفكّ التشفير بسطرٍ خام ويقصّ إلى 300 و200 للحقلين اللذين كانا CharField.
"""

from django.db import migrations

import core.fields
from core.encryption_sweep import sweep

#: (النموذج، الحقل، قصُّ التراجع أو None) — الحقول الستّة.
_COLUMNS = (
    ("AbsenceExcuse", "notes", None),
    ("AbsenceExcuse", "override_reason", None),
    ("AbsenceExcuse", "rejection_reason", None),
    ("TardinessExcuse", "reason", 300),
    ("ExcusedExit", "reason", None),
    ("ExitPermit", "note", 200),
)


def encrypt_existing(apps, schema_editor):
    """القراءةُ متسامحةٌ مع الصريح والكتابةُ تُشفّر؛ فإعادةُ التشغيل لا تُشفّر مرّتين."""
    by_model: dict[str, list[str]] = {}
    for model_name, field, _cut in _COLUMNS:
        by_model.setdefault(model_name, []).append(field)
    for model_name, fields in by_model.items():
        sweep(apps.get_model("operations", model_name), fields)


def decrypt_existing(apps, schema_editor):
    from core.models import decrypt_field

    for model_name, field, cut in _COLUMNS:
        model = apps.get_model("operations", model_name)
        table = schema_editor.quote_name(model._meta.db_table)
        col = schema_editor.quote_name(field)
        pk_col = schema_editor.quote_name(model._meta.pk.column)
        with schema_editor.connection.cursor() as cursor:
            cursor.execute(f"SELECT {pk_col}, {col} FROM {table}")  # noqa: S608
            rows = cursor.fetchall()
            for pk, value in rows:
                plain = decrypt_field(value or "")
                if cut:
                    plain = plain[:cut]
                cursor.execute(
                    f"UPDATE {table} SET {col} = %s WHERE {pk_col} = %s",  # noqa: S608
                    [plain, pk],
                )


def _alter(model_name, name, **kwargs):
    return migrations.AlterField(
        model_name=model_name, name=name, field=core.fields.EncryptedTextField(**kwargs)
    )


class Migration(migrations.Migration):
    dependencies = [
        ("operations", "0104_exit_clinic_return_alert"),
    ]

    operations = [
        _alter("absenceexcuse", "notes", blank=True, verbose_name="بيان"),
        _alter(
            "absenceexcuse", "override_reason", blank=True, verbose_name="سببُ القبول بعد المهلة"
        ),
        _alter(
            "absenceexcuse",
            "rejection_reason",
            blank=True,
            db_default="",
            default="",
            verbose_name="سببُ الرفض",
        ),
        _alter("tardinessexcuse", "reason", blank=True, max_length=300, verbose_name="بيان العذر"),
        _alter("excusedexit", "reason", blank=True, verbose_name="السبب (لواضعه وحدَه)"),
        _alter("exitpermit", "note", blank=True, max_length=200, verbose_name="تفصيل العذر"),
        migrations.RunPython(encrypt_existing, decrypt_existing),
    ]
