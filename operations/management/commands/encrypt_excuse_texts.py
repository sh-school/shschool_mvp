"""encrypt_excuse_texts — يشفّر ما بقي صريحاً من نصوص الأعذار (U-12، دالّةُ الكنس في core.encryption_sweep).

سدُّ فجوة النشر: النسخةُ القديمة تخدم أثناء ما قبل النشر فقد تكتب نصّاً صريحاً بعد ملء الهجرة،
فيُشغَّل `--apply` في كلّ pre-deploy. لا يطبع نصّاً — أعداداً فقط.

  python manage.py encrypt_excuse_texts            # معاينة: لا يكتب
  python manage.py encrypt_excuse_texts --apply    # يكنس ثمّ يعيد العدّ (يفشل إن بقي صفّ)
  python manage.py encrypt_excuse_texts --check    # يفشل إن بقي صفٌّ صريح
"""

from typing import Any

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.encryption_sweep import FIELDS, count_plaintext, sweep


class Command(BaseCommand):
    help = "يشفّر نصوص الأعذار الصريحة (معاينة بالعدّ وحده، --apply، --check)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--apply", action="store_true", help="يشفّر الصفوف الصريحة")
        parser.add_argument("--check", action="store_true", help="يفشل إن بقي صفٌّ صريح")

    def handle(self, *args: Any, **options: Any) -> None:
        if options["apply"]:
            for app, name, fields in FIELDS:
                sweep(apps.get_model(app, name), fields)
        remaining = 0
        for app, name, fields in FIELDS:
            model = apps.get_model(app, name)
            for f in fields:
                n = count_plaintext(model, f)
                remaining += n
                self.stdout.write(f"{name}.{f}: {n}")
        if (options["apply"] or options["check"]) and remaining:
            raise CommandError(f"بقي {remaining} صفٌّ صريح")
