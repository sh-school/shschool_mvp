"""طابورُ مزامنة الخارطة: الطلباتُ المدموجةُ التي لم يرد رقمُها في حقل `pr` لأيِّ بندٍ (MAE-11، W-20260929-010) — قراءةٌ فقط، لا يكتب شيئاً.

    python manage.py roadmap_unsynced

يقرأ GitHub العامّ بالجلب الشرطيّ نفسِه الذي تستعمله لوحةُ «مزامنةُ الخارطة»، ويطبع رقمَ كلّ طلبٍ وعمرَ دمجه بالساعات.
تقرؤه «0701 · تحديث الخارطة» (أو أيُّ مطوّر) لتعرف ما بقي. والأرقامُ هنا لا في اللوحة (لا رقمَ طلبٍ في `contract.py`).
"""

from __future__ import annotations

import time
from typing import Any

from django.core.management.base import BaseCommand

from command_center.collectors import github, sync


class Command(BaseCommand):
    help = "الطلباتُ المدموجةُ التي لم تُذكر في الخارطة (قراءةٌ فقط)"

    def now(self) -> float:
        return time.time()

    def handle(self, *args: Any, **options: Any) -> None:
        merged = github.fetch(sync.MERGED_PATH, sync.reduce_merged)
        if merged is None:
            self.stderr.write("تعذّرت قراءةُ GitHub (شبكةٌ أو حدُّ الطلبات)")
            return
        raw = merged.get("prs")
        prs: list[list[float]] = raw if isinstance(raw, list) else []
        missing, excluded = sync.pending(prs, sync.synced_numbers())
        mentioned = sync.mentioned_numbers()
        moment = self.now()
        if excluded:
            self.stdout.write(
                f"استُثني {excluded} طلباً ملفّاتُه هجراتُ الخارطة واختباراتُها فقط (لا بندَ لها)."
            )
        if not missing:
            self.stdout.write("كلُّ المدموج مُزامَنٌ في حقل الطلب.")
            return
        self.stdout.write(f"{len(missing)} طلباً دُمج ولم يرد في حقل الطلب (من آخر {len(prs)}):")
        for number, merged_at in missing:
            hours = (moment - merged_at) / 3600
            mark = "متأخّر" if hours > sync.GRACE_HOURS else "ضمن المهلة"
            note = " — مذكورٌ في ملاحظةٍ فقط" if number in mentioned else ""
            self.stdout.write(f"  #{number} — قبل {hours:.0f} س ({mark}){note}")
