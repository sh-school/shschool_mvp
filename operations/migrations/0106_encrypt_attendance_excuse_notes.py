"""W-20261216-005 (U-12، البطاقة 3): تشفير بيان العذر في سجلّ الحضور StudentAttendance.

تغييرُ الحقل وحده بلا RunPython: الجدولُ أكبرُ جداول التشغيل، ونوعُ العمود (text) لا يتغيّر
فلا تطول الهجرةُ ولا يُقفل الجدول. يُملأ الموجود بـ`encrypt_excuse_texts --apply` في ما قبل النشر.
"""

from django.db import migrations

import core.fields


class Migration(migrations.Migration):
    dependencies = [
        ("operations", "0105_encrypt_excuse_texts"),
    ]

    operations = [
        migrations.AlterField(
            model_name="studentattendance",
            name="excuse_notes",
            field=core.fields.EncryptedTextField(blank=True, verbose_name="بيان العذر"),
        ),
    ]
