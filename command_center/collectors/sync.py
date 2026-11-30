"""لوحةُ «مزامنةُ الخارطة» — طلباتٌ دُمجت ولم يُذكر رقمُها في أيِّ بندٍ من الخارطة بعدُ (MAE-11، W-20260928-017؛ D-50م).

القاعدةُ في `CLAUDE.md` («الخارطةُ الحيّةُ تُحدَّث بعد كلّ دمجٍ»): كلُّ جلسةٍ تُبلِغ «0701 · تحديث الخارطة» بعملها فورَ اندماج طلبها،
وكانت المطابقةُ يدويّةً فيتأخّر إغلاقُ البنود أو يُنسى. هنا تُحسب آليّاً: الطلباتُ المدموجةُ (GitHub العامّ، آخرُ مئةِ طلبٍ مغلق، عدا الآليّة
bots كـDependabot) مقابلَ الأرقام `#N` المذكورة في حقل `pr` من بنود الخارطة. رقمٌ لا يُذكر فيه = «لم يُزامَن».

- **لا هجرةَ ولا لمسَ لـ`roadmap/`** (ملكُ «0701»): قراءةٌ فقط من جدول البنود.
- **أرقامٌ فقط في اللوحة** (`contract.py`: لا نصَّ ولا رقمَ طلبٍ من طرفٍ ثالث): العددُ وعمرُ الأقدم. وقائمةُ الأرقام نفسِها بأمرٍ
  `python manage.py roadmap_unsynced` — هو «طابورُ المزامنة» الذي تقرؤه 0701.
- **مهلةٌ طبيعيّة**: لا يُعدّ «متأخّراً» ما دُمج قبل أقلَّ من 24 ساعة (W-20260929-010: كانت 36). بعدها «انتبه».
  ولا أحمرَ: الخارطةُ خطّةٌ لا نظامٌ حيّ (كلوحة الخارطة).
- **المطابقةُ بحقل `pr` وحدَه** (W-20260929-010): الطلبُ «مُزامَنٌ» إن ورد في `RoadmapItem.pr` لبندٍ؛ وورودُه في `note` أو `ref` فقط
  لا يُزامنه (لا تتغيّر به حالةُ بندٍ ولا مرجعُه)، بل يُعدّ في مقياسٍ مستقلٍّ «مذكورٌ في ملاحظةٍ فقط» ليراه من يغلق البند.
- **هجراتُ الخارطة مستثناةٌ** (W-20261130-012): طلبٌ كلُّ ملفّاتِه تحت `roadmap/migrations/` أو `tests/` لا بندَ له أصلاً،
  فلا يُعدّ «لم يُزامَن» ولا «متأخّراً»، ويُعدّ وحدَه في مقياسٍ مستقلّ. الحكمُ بالملفّات لا بالعنوان، ويُجلب لكلّ رقمٍ غيرِ مُزامَن
  مرّةً واحدة ثمّ يُحفظ الحكم (ملفّاتُ الطلب المدموج ثابتة). فشلُ الجلب يُبقي الطلبَ معدوداً.
"""

from __future__ import annotations

import re
import time
from typing import Any

from django.core.cache import cache

from command_center import contract
from command_center.collectors import github
from command_center.collectors.publish import failed, publish
from roadmap.models import RoadmapItem

PANEL = "sync"
MERGED_PATH = "pulls?state=closed&sort=updated&direction=desc&per_page=100"
FILES_PATH = "pulls/{number}/files?per_page=100"
#: أقصى ما تعيده صفحةُ ملفّات الطلب الواحدة في GitHub؛ الصفحةُ الممتلئةُ قد تُخفي ملفّاتٍ بعدها فلا حكمَ بالاستثناء.
FILES_PAGE = 100
#: مساراتُ هجرات الخارطة واختباراتها — الطلبُ الذي كلُّ ملفّاته تحتها لا بندَ له في الخارطة (W-20261130-012).
MIGRATION_DIRS = ("roadmap/migrations/", "tests/")
VERDICT_PREFIX = "qcc:sync:mig:"
#: حكمُ الملفّات ثابتٌ لطلبٍ مدموج؛ شهرٌ يكفي ويُعاد الجلبُ بعده عند الحاجة فقط.
VERDICT_TTL = 30 * 24 * 3600
GRACE_HOURS = 24
_REF = re.compile(r"#(\d{2,6})\b")


def reduce_merged(payload: Any) -> dict[str, Any] | None:
    """أرقامُ الطلبات المدموجة وأزمنةُ دمجها، بلا عناوينَ ولا كتّاب؛ وتُستثنى الآليّةُ (bots)."""
    if not isinstance(payload, list):
        return None
    prs: list[list[float]] = []
    for pull in payload:
        if not isinstance(pull, dict) or not pull.get("merged_at"):
            continue
        raw_user = pull.get("user")
        user: dict[str, Any] = raw_user if isinstance(raw_user, dict) else {}
        if user.get("type") == "Bot" or str(user.get("login", "")).endswith("[bot]"):
            continue
        number, merged = pull.get("number"), github.epoch(pull.get("merged_at"))
        if isinstance(number, int) and not isinstance(number, bool) and merged is not None:
            prs.append([number, merged])
    return {"prs": prs, "full": len(payload) >= 100}


def reduce_files(payload: Any) -> dict[str, Any] | None:
    """خلاصةُ ملفّاتِ طلبٍ واحد: `migration_only` إن كانت كلُّ ملفّاتِه تحت هجرات الخارطة واختباراتها — بلا أسماءِ ملفّات."""
    if not isinstance(payload, list):
        return None
    names: list[str] = []
    for entry in payload:
        if not isinstance(entry, dict) or not isinstance(entry.get("filename"), str):
            return None
        names.append(entry["filename"])
    complete = 0 < len(names) < FILES_PAGE
    return {"migration_only": complete and all(n.startswith(MIGRATION_DIRS) for n in names)}


def migration_only(number: int) -> bool:
    """هل كلُّ ملفّاتِ الطلب هجراتُ خارطةٍ واختبارات؟ يُجلب مرّةً لكلّ رقم ثمّ يُحفظ الحكم؛ فشلُ الجلب لا يُحفظ فيبقى الطلبُ معدوداً."""
    key = VERDICT_PREFIX + str(number)
    cached = cache.get(key)
    if isinstance(cached, bool):
        return cached
    summary = github.fetch(FILES_PATH.format(number=number), reduce_files)
    if summary is None:
        return False
    verdict = summary.get("migration_only") is True
    cache.set(key, verdict, VERDICT_TTL)
    return verdict


def _numbers(texts: tuple[str, ...]) -> set[int]:
    return {int(n) for text in texts for n in _REF.findall(text or "")}


def synced_numbers() -> set[int]:
    """الأرقامُ `#N` في حقل `pr` لأيّ بند — وحدَه هو المزامنة (W-20260929-010)."""
    found: set[int] = set()
    for (pr,) in RoadmapItem.objects.values_list("pr"):
        found |= _numbers((pr,))
    return found


def mentioned_numbers() -> set[int]:
    """الأرقامُ المذكورةُ في `pr` أو `note` أو `ref` — حدٌّ أعلى للمُزامَن، يُقارَن به لكشف «ذُكر في ملاحظةٍ فقط»."""
    found: set[int] = set()
    for pr, note, ref in RoadmapItem.objects.values_list("pr", "note", "ref"):
        found |= _numbers((pr, note, ref))
    return found


def unsynced(prs: list[list[float]], known: set[int]) -> list[tuple[int, float]]:
    """(رقم، زمنُ الدمج) لكلّ طلبٍ لم يُذكر، الأقدمُ أوّلاً."""
    return sorted(((int(n), float(at)) for n, at in prs if int(n) not in known), key=lambda x: x[1])


def pending(prs: list[list[float]], known: set[int]) -> tuple[list[tuple[int, float]], int]:
    """الطلباتُ غيرُ المُزامَنة بعد استثناءِ هجرات الخارطة، وعددُ المستثنى منها — يستعملها اللوحةُ والأمرُ معاً."""
    kept: list[tuple[int, float]] = []
    excluded = 0
    for number, merged_at in unsynced(prs, known):
        if migration_only(number):
            excluded += 1
        else:
            kept.append((number, merged_at))
    return kept, excluded


def level(late: int) -> str:
    return contract.WARN if late else contract.OK


def collect(now: float | None = None) -> None:
    moment = time.time() if now is None else now
    merged = github.fetch(MERGED_PATH, reduce_merged)
    if merged is None:
        failed(PANEL, "github")
        return
    raw = merged.get("prs")
    prs: list[list[float]] = raw if isinstance(raw, list) else []
    missing, excluded = pending(prs, synced_numbers())
    mentioned = mentioned_numbers()
    note_only = sum(1 for number, _ in missing if number in mentioned)
    late = [item for item in missing if (moment - item[1]) / 3600 > GRACE_HOURS]
    total = len(prs)
    synced = total - len(missing)
    gauge: float | None
    if not total:
        headline, gauge = "لا طلباتٍ مدموجةً في العيّنة", None
    elif not missing:
        headline, gauge = "كلُّ المدموج مُزامَنٌ في حقل الطلب", 100
    else:
        headline = f"{len(missing)} طلباً دُمج ولم يُزامَن"
        gauge = 100 * synced / total
    publish(
        PANEL,
        status=level(len(late)),
        headline=headline,
        gauge=gauge,
        # أربعةُ مؤشّراتٍ تُعرض فقط (contract.MAX_METRICS)، فحُذف «أقدمُ غيرِ مُزامَن» لصالح المستثنى؛ عمرُ كلِّ طلبٍ في الأمر.
        metrics=(
            ("مدموجٌ لم يُزامَن", len(missing)),
            ("متأخّرٌ فوق 24 س", len(late)),
            ("هجراتُ خارطةٍ مستثناة", excluded),
            ("مذكورٌ في ملاحظةٍ فقط", note_only),
            ("في العيّنة" + (" (محدودة)" if merged.get("full") else ""), total),
        ),
    )
