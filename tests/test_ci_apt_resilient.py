"""حارسُ مرونة apt في وظائف CI — W-20261022-024 ثمّ W-20261201-004.

مرآةُ apt تبطؤ أو تنقطع على بعض الـrunners، فيسقط التثبيتُ بعطل شبكةٍ عابرٍ ويحمرّ main بعد الدمج ويتخطّى
Railway النشر. يضمن هذا الحارسُ بلا شبكةٍ أنّ **كلَّ** وظيفةٍ في كلّ ملفِّ سير عملٍ فيها `apt-get install` تكتب
إعدادَ apt (الإجراء apt-resilient) قبل أوّل تثبيت، وأنّ كلَّ خطوة تثبيتٍ لها مهلةٌ صريحةٌ وإعادةُ محاولة.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
_APT_ACTION = "./.github/actions/apt-resilient"
_BROWSER_JOBS = ("axe-a11y", "e2e")
# يلتقط `apt-get install` و`apt-get -y install` و`apt install` معاً
_APT_INSTALL = re.compile(r"\bapt(?:-get)?\s+(?:-\S+\s+)*install\b")
_REQUIRED_IN_STEP = (
    "for attempt in 1 2",
    "apt-get update",
    "timeout 240",
    "&& break",
    "exit 1",
    "pkill -x apt-get",
    "pkill -x dpkg",
    "dpkg --configure -a",
)


def _installs(step: dict) -> bool:
    return bool(_APT_INSTALL.search(step.get("run", "")))


def _jobs_that_install() -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {}
    for path in sorted((_ROOT / ".github/workflows").glob("*.yml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name, job in doc["jobs"].items():
            steps = job.get("steps") or []
            if any(_installs(s) for s in steps):
                found[f"{path.name}:{name}"] = steps
    return found


def _violations(job: str, steps: list[dict]) -> list[str]:
    problems: list[str] = []
    uses = [s.get("uses", "") for s in steps]
    first_install = next(i for i, s in enumerate(steps) if _installs(s))
    if _APT_ACTION not in uses[:first_install]:
        problems.append(f"{job}: بلا apt-resilient قبل أوّل تثبيت")
    elif not any("actions/checkout" in u for u in uses[: uses.index(_APT_ACTION)]):
        problems.append(f"{job}: الإجراءُ المحلّيّ قبل سحب المستودع")
    for step in steps:
        if not _installs(step):
            continue
        label = f"{job}: {step.get('name')}"
        if not isinstance(step.get("timeout-minutes"), int):
            problems.append(f"{label} بلا timeout-minutes")
        problems.extend(
            f"{label} ينقصها «{piece}»" for piece in _REQUIRED_IN_STEP if piece not in step["run"]
        )
    return problems


def test_the_apt_config_sets_retries_and_a_connection_timeout():
    doc = yaml.safe_load(
        (_ROOT / ".github/actions/apt-resilient/action.yml").read_text(encoding="utf-8")
    )
    run = doc["runs"]["steps"][0]["run"]
    assert "Acquire::Retries" in run and "Acquire::http::Timeout" in run
    assert "DPkg::Lock::Timeout" in run, "انتظارُ قفل dpkg بدل الاصطدام به"


def test_every_job_that_installs_with_apt_is_resilient():
    jobs = _jobs_that_install()
    # لا يمرّ الحارسُ فارغاً لو انكسر الاكتشاف
    assert {"quality-gate.yml:e2e", "security-scan.yml:django-check", "backup.yml:backup"} <= set(
        jobs
    )
    offenders = [p for job, steps in jobs.items() for p in _violations(job, steps)]
    assert not offenders, "\n".join(offenders)


@pytest.mark.parametrize("broken", ["apt-resilient", "حلقة الإعادة"])
def test_the_guard_fails_when_any_job_loses_a_protection(broken: str):
    for job, steps in _jobs_that_install().items():
        mutated = copy.deepcopy(steps)
        if broken == "apt-resilient":
            mutated = [s for s in mutated if s.get("uses") != _APT_ACTION]
        else:
            step = next(s for s in mutated if _installs(s))
            step["run"] = step["run"].replace("for attempt in 1 2", "")
        assert _violations(job, mutated), f"{job}: لم يُكتشف حذفُ {broken}"


def test_browser_download_steps_have_a_step_timeout_and_a_retry():
    doc = yaml.safe_load((_ROOT / ".github/workflows/quality-gate.yml").read_text(encoding="utf-8"))
    for job in _BROWSER_JOBS:
        downloads = [
            s for s in doc["jobs"][job]["steps"] if "playwright install" in s.get("run", "")
        ]
        assert downloads, job
        for step in downloads:
            assert isinstance(step.get("timeout-minutes"), int), f"{job}: {step.get('name')}"
            assert "for attempt in 1 2" in step["run"], f"{job}: {step.get('name')}"
            assert (
                "pkill -x apt-get" in step["run"]
            ), f"{job}: {step.get('name')} بلا إنهاء apt اليتيم قبل الإعادة"


def test_the_redis_step_of_native_postgres_cannot_hang_forever():
    doc = yaml.safe_load(
        (_ROOT / ".github/actions/native-postgres/action.yml").read_text(encoding="utf-8")
    )
    step = next(s for s in doc["runs"]["steps"] if "redis-server" in s.get("run", ""))
    assert "timeout 240" in step["run"]
    assert "for attempt in 1 2" in step["run"]
    assert "pkill -x apt-get" in step["run"]


def test_composite_action_steps_never_declare_timeout_minutes():
    """`timeout-minutes` يجوز في خطوات الوظيفة لا داخل إجراءٍ مركّب: يُسقط تحميلَ الملفّ كلَّه (#1239: Unexpected value)."""
    offenders = []
    for path in sorted((_ROOT / ".github/actions").glob("*/action.yml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        for i, step in enumerate((doc.get("runs") or {}).get("steps") or []):
            if "timeout-minutes" in step:
                offenders.append(f"{path.parent.name}:step[{i}]")
    assert not offenders, offenders
