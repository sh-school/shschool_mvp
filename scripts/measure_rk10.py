"""قياسُ RK10 — عددُ أسرار النسخ الاحتياطي الباقية في المستودع أو في المنظّمة (REP-15).

يقرأ عبر `gh api` أسماءَ الأسرار وحدها (لا قيمَ لها)، ويتحقّق أن سياسةَ فروع البيئة `backup`
مخصّصةٌ وفيها `main` وحدَه. لا يكتب شيئاً ولا يحذف.

الاستعمال:   python scripts/measure_rk10.py [--repo <owner/name>]

الخروج:  0 = RK10 صفر والسياسة سليمة،  1 = بقيّة أسرار أو سياسةٌ غير سليمة،  3 = تعذّر القياس.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Iterable
from typing import Any

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_UNMEASURED = 3

#: أسماءُ أسرار النسخ بالضبط
EXACT_NAMES = frozenset({"BACKUP_PASSPHRASE", "DATABASE_PUBLIC_URL", "DATABASE_BACKUP_URL"})
#: بادئاتُ أسرار النسخ (R2 وحاويةُ Railway)
PREFIXES = ("R2_", "RAILWAY_BACKUP_S3_")
ENVIRONMENT = "backup"
ALLOWED_POLICY = [("branch", "main")]


class MeasureError(Exception):
    """تعذّر القياس: غياب gh، أو رفضٌ غير 403، أو استجابةٌ غير متوقّعة."""


class ForbiddenError(MeasureError):
    """رفضُ الطلب بـ403 — يُطبع «غير مقيس» لا صفراً."""


def backup_secret_names(names: Iterable[str]) -> list[str]:
    """يُعيد أسماءَ أسرار النسخ من القائمة مرتّبةً بلا تكرار (دالّةٌ نقيّة)."""
    return sorted({name for name in names if name in EXACT_NAMES or name.startswith(PREFIXES)})


def policy_is_sound(policies: Iterable[tuple[str, str]], custom: bool) -> bool:
    """سياسةُ الفروع سليمةٌ إن كانت مخصّصةً ولا تحوي إلا فرع main (دالّةٌ نقيّة)."""
    return custom and list(policies) == ALLOWED_POLICY


def verdict(
    repo_hits: list[str], org_hits: list[str] | None, policy_sound: bool
) -> tuple[int, int | None]:
    """يُعيد (رمزَ الخروج، RK10). org_hits = None يعني رفضَ قراءة أسرار المنظمة فيكون القياسُ «غير مقيس»."""
    if org_hits is None:
        return EXIT_UNMEASURED, None
    rk10 = len(repo_hits) + len(org_hits)
    if rk10 == 0 and policy_sound:
        return EXIT_OK, 0
    return EXIT_FAIL, rk10


def _gh(args: list[str]) -> str:
    """ينفّذ gh ويُعيد خرجَه، ولا يطبع خرجَ الخطأ لئلّا يتسرّب شيءٌ من الاستجابة."""
    try:
        proc = subprocess.run(  # noqa: S603 — أوامرُ gh ثابتةٌ من هذا الملفّ، وكلُّ الطلبات قراءة
            ["gh", *args],  # noqa: S607 — gh من PATH كما تستعمله بقيّة السكربتات
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
    except FileNotFoundError as exc:
        raise MeasureError("أداةُ gh غير مثبّتة") from exc
    if proc.returncode != 0:
        match = re.search(r"HTTP (\d{3})", proc.stderr or "")
        if match and match.group(1) == "403":
            raise ForbiddenError("رُفض الطلب (403)")
        code = match.group(1) if match else "غير معروف"
        raise MeasureError(f"فشل gh (HTTP {code})")
    return proc.stdout


def _api(path: str) -> Any:
    data: Any = json.loads(_gh(["api", path]))
    return data


def _repo_secret_names(repo: str) -> list[str]:
    """أسماءُ أسرار المستودع كلّها، بصفحاتٍ حتى يكتمل العدد."""
    names: list[str] = []
    page = 1
    while True:
        data = _api(f"repos/{repo}/actions/secrets?per_page=100&page={page}")
        batch = [item["name"] for item in data.get("secrets", [])]
        names.extend(batch)
        if not batch or len(names) >= int(data.get("total_count", 0)):
            return names
        page += 1


def _org_secret_names(org: str) -> list[str] | None:
    """أسماءُ أسرار المنظّمة، أو None إن رُفض الطلبُ بـ403."""
    try:
        data = _api(f"orgs/{org}/actions/secrets?per_page=100")
    except ForbiddenError:
        return None
    return [item["name"] for item in data.get("secrets", [])]


def _backup_env_policy(repo: str) -> tuple[bool, list[tuple[str, str]]]:
    """يُعيد (هل السياسة مخصّصة، قائمةُ (نوع، اسم) لقواعد فروع البيئة backup)."""
    env = _api(f"repos/{repo}/environments/{ENVIRONMENT}")
    custom = bool((env.get("deployment_branch_policy") or {}).get("custom_branch_policies"))
    if not custom:
        return False, []
    data = _api(f"repos/{repo}/environments/{ENVIRONMENT}/deployment-branch-policies")
    policies = [(p.get("type", ""), p.get("name", "")) for p in data.get("branch_policies", [])]
    return True, policies


def _measure(repo: str) -> dict[str, Any]:
    repo_names = backup_secret_names(_repo_secret_names(repo))
    org_names = _org_secret_names(repo.split("/", 1)[0])
    org_hits = None if org_names is None else backup_secret_names(org_names)
    custom, policies = _backup_env_policy(repo)
    sound = policy_is_sound(policies, custom)
    code, rk10 = verdict(repo_names, org_hits, sound)
    names = repo_names + (org_hits or [])
    return {
        "repo": repo,
        "rk10": rk10,
        "names": names,
        "org_measured": org_hits is not None,
        "policy_sound": sound,
        "exit": code,
    }


def _line(result: dict[str, Any]) -> str:
    """السطرُ العربيّ الختاميّ: يذكر العدد أو «غير مقيس»، ولا يُظهر أيَّ قيمة."""
    if result["rk10"] is None:
        return "RK10 غير مقيس: أسرارُ المنظّمة مرفوضةٌ (403)، فلا يُعدّ الصفرُ قياساً."
    if result["exit"] == EXIT_OK:
        return "RK10 = 0 — وسياسةُ فروع البيئة backup سليمة (main وحده)."
    if result["rk10"] > 0:
        return f"RK10 = {result['rk10']} — أسماءُ النسخ الباقية: {', '.join(result['names'])}"
    return "RK10 = 0 لكنّ سياسةَ فروع البيئة backup غير سليمة (المطلوب main وحده)."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="قياسُ RK10 — أسرارُ النسخ الباقية (قراءة فقط)")
    parser.add_argument("--repo", help="owner/name؛ الافتراضيّ المستودعُ الحاليّ عبر gh")
    args = parser.parse_args(argv)
    try:
        repo = (
            args.repo
            or _gh(["repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"]).strip()
        )
        result = _measure(repo)
    except MeasureError as exc:
        result = {
            "repo": args.repo or "",
            "rk10": None,
            "names": [],
            "exit": EXIT_UNMEASURED,
            "reason": str(exc),
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        print(f"RK10 غير مقيس: {exc}")
        return EXIT_UNMEASURED
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(_line(result))
    return int(result["exit"])


if __name__ == "__main__":
    sys.exit(main())
