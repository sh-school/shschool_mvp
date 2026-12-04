"""نافذةُ النشر: لا دمجَ إلى main وقتَ الدوام إلّا الإصلاحَ العاجل.

كلُّ دمجٍ إلى main نشرٌ فوريٌّ على Railway. وحادثة 2026-09-17 نُشرت 09:15 صباح
يومِ دوام فسقط الموقعُ على المدرسة كلِّها ثلاثَ ساعاتٍ ونصفاً. قرارُ المالك:
لا نشرَ من الأحد إلى الخميس بين 07:00 و14:00 بتوقيت قطر.

يُفرض في طابور الدمج (`merge_group`) وحدَه — هناك يقع النشرُ فعلاً. والإصلاحُ
العاجل يمرّ بوسم الطلب بـ`LABEL`؛ وإلّا خرج الطلبُ من الطابور ويُعاد بعد 14:00.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime, timedelta, timezone

# قطر بلا توقيتٍ صيفيّ، فالإزاحةُ الثابتة تغني عن قاعدة المناطق الزمنيّة.
QATAR = timezone(timedelta(hours=3))
SCHOOL_DAYS = {6, 0, 1, 2, 3}  # الأحد..الخميس في `weekday()`
WINDOW_START_HOUR = 7
WINDOW_END_HOUR = 14
LABEL = "نشر-عاجل"
# هامشُ الطابور (REP-16، قرارُ المالك 2026-12-04): النشرُ يقع بعد فحوص main بنحو نصف ساعة،
# فطلبٌ يُدمج 06:50 ينشر 07:20 داخل الدوام؛ لذا يُمنع الدمجُ من ساعةٍ قبل بداية النافذة.
QUEUE_MARGIN_MINUTES = 60

_QUEUE_PR_RE = re.compile(r"/pr-(\d+)-")


def in_school_hours(now: datetime) -> bool:
    local = now.astimezone(QATAR)
    return local.weekday() in SCHOOL_DAYS and WINDOW_START_HOUR <= local.hour < WINDOW_END_HOUR


def in_queue_block(now: datetime) -> bool:
    """منعُ طابور الدمج: نافذةُ الدوام مع هامشٍ قبل بدايتها (06:00 بالإعدادات الحالية)."""
    local = now.astimezone(QATAR)
    minute_of_day = local.hour * 60 + local.minute
    start = WINDOW_START_HOUR * 60 - QUEUE_MARGIN_MINUTES
    return local.weekday() in SCHOOL_DAYS and start <= minute_of_day < WINDOW_END_HOUR * 60


def queued_pr_number(head_ref: str) -> int | None:
    match = _QUEUE_PR_RE.search(head_ref)
    return int(match.group(1)) if match else None


def pr_labels(repo: str, number: int) -> list[str]:
    # وسائطُ ثابتةٌ بلا shell، وgh على PATH في مشغّلات GitHub.
    argv = ["gh", "api", f"repos/{repo}/pulls/{number}", "--jq", "[.labels[].name]"]
    result = subprocess.run(argv, check=True, capture_output=True, text=True)  # noqa: S603
    return json.loads(result.stdout)


def decide(event: str, now: datetime, labels: list[str] | None) -> tuple[bool, str]:
    """(مسموح؟، الرسالة)."""
    local = now.astimezone(QATAR).strftime("%A %H:%M")
    if event != "merge_group":
        # الحدثُ غيرُ الطابور لا يُمنع أبداً؛ الرسالةُ تشرح الوضعَ فقط.
        if in_school_hours(now):
            return True, (
                f"وقت الدوام ({local}) — الفحص لا يمنع هنا؛ طابور الدمج سيرفض الطلب "
                f"من 06:00 حتى 14:00 ما لم يُوسم بـ«{LABEL}»."
            )
        return True, f"خارج الدوام ({local} بتوقيت قطر) — النشر مسموح."
    if not in_queue_block(now):
        return True, f"خارج نافذة الطابور ({local} بتوقيت قطر) — النشر مسموح."
    if labels and LABEL in labels:
        return True, f"وقت الطابور ({local}) لكنّ الطلب موسومٌ «{LABEL}» — يمرّ إصلاحاً عاجلاً."
    return False, (
        f"وقت الطابور ({local} بتوقيت قطر): الدمج إلى main نشرٌ فوريّ يقع بعد فحوص main "
        f"بنحو نصف ساعة، والمنعُ يبدأ 06:00 (هامش ساعة قبل الدوام 07:00) ويمتدّ حتى 14:00 "
        f"الأحد–الخميس. أعد الأمر بعد 14:00، أو وسم الطلب بـ«{LABEL}» إن كان إصلاحاً عاجلاً."
    )


def main() -> int:
    event = os.environ.get("EVENT", "")
    now = datetime.now(UTC)
    labels = None
    if event == "merge_group" and in_queue_block(now):
        number = queued_pr_number(os.environ.get("HEAD_REF", ""))
        if number is not None:
            labels = pr_labels(os.environ["REPO"], number)
    allowed, message = decide(event, now, labels)
    print(message if allowed else f"::error::{message}")
    return 0 if allowed else 1


if __name__ == "__main__":
    sys.exit(main())
