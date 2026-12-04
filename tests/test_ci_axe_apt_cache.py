"""حارسُ ذاكرة حزم apt لوظيفتَي axe-a11y وe2e — W-20261106-015.

مرآةُ azure.archive.ubuntu.com تبطؤ فتأكل مهلةَ الوظيفتين (20 دقيقة) قبل الاختبارات. الحلّ: حزمُ .deb من ذاكرةٍ تُحفظ من push إلى main.
يقرأ YAML بلا شبكة.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "quality-gate.yml"
RESTORE = "actions/cache/restore@55cc8345863c7cc4c66a329aec7e433d2d1c52a9"
SAVE = "actions/cache/save@55cc8345863c7cc4c66a329aec7e433d2d1c52a9"
# W-20261204-006: الوظائفُ الخمسُ الإضافيّة تستعيد حزمَ apt من الذاكرة نفسها بعد أن سقطت #1595 بمرآةٍ بطيئة
CONSUMERS = (
    "axe-a11y",
    "e2e",
    "pytest-shards",
    "migrated-db-cache",
    "mypy",
    "migration-linter",
    "fast-guards",
)
SAVER = "apt-deb-cache-save"


def _jobs() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]


def _is_apt_restore(step: dict) -> bool:
    """خطوةُ استعادةِ حزم apt: تُعرَف بمسارها، لأنّ وظيفةَ migrated-db-cache تبدأ بخطوةِ فحصِ وجودٍ من النوع نفسه."""
    return step.get("uses", "").startswith(RESTORE) and "apt-archives" in step.get("with", {}).get(
        "path", ""
    )


def _touches_apt(step: dict) -> bool:
    """خطوةٌ تشغّل apt: apt-get، أو playwright (يشغّله بـ--with-deps)، أو إجراءٌ مركَّبٌ يثبّت حزماً."""
    run = step.get("run") or ""
    uses = step.get("uses") or ""
    return (
        "apt-get" in run
        or "playwright install" in run
        or uses.endswith("apt-resilient")
        or uses.endswith("native-postgres")
    )


def _first_index(steps: list[dict], pred) -> int:
    for i, step in enumerate(steps):
        if pred(step):
            return i
    raise AssertionError("الخطوةُ غائبة")


@pytest.mark.parametrize("job", CONSUMERS)
def test_conf_then_restore_precede_the_first_apt_step(job):
    steps = _jobs()[job]["steps"]
    conf = _first_index(steps, lambda s: "Dir::Cache::archives" in (s.get("run") or ""))
    restore = _first_index(steps, _is_apt_restore)
    first_apt = _first_index(steps, _touches_apt)
    assert conf < restore < first_apt, (job, conf, restore, first_apt)
    # شرطُ أولِ خطوةِ apt في الوظيفة يُنسخ حرفيًّا على خطوتَي الذاكرة (إن وُجد، وإلّا فلا شرطَ على أيٍّ منها)
    apt_if = steps[first_apt].get("if")
    assert steps[conf].get("if") == apt_if == steps[restore].get("if"), job


def test_every_job_running_apt_get_is_a_consumer_except_the_saver():
    """وظيفةٌ تستدعي apt-get في run بلا ذاكرةٍ تُنزّل من المرآة البطيئة كلَّ مرّة — فتُضاف إلى CONSUMERS."""
    jobs = _jobs()
    with_apt = sorted(
        name
        for name, job in jobs.items()
        if any("apt-get" in (s.get("run") or "") for s in job.get("steps", []))
    )
    missing = [name for name in with_apt if name != SAVER and name not in CONSUMERS]
    assert not missing, f"وظائفُ apt بلا ذاكرة: {missing}"


@pytest.mark.parametrize("job", CONSUMERS)
def test_conf_keeps_downloaded_packages_in_a_user_owned_dir(job):
    steps = _jobs()[job]["steps"]
    run = next(s["run"] for s in steps if "Dir::Cache::archives" in (s.get("run") or ""))
    assert "/etc/apt/apt.conf.d/" in run
    assert 'APT::Keep-Downloaded-Packages "true"' in run
    assert 'mkdir -p "$HOME/apt-archives/partial"' in run


@pytest.mark.parametrize("job", CONSUMERS)
def test_restore_never_fails_the_job_and_key_has_os_playwright_and_fingerprint(job):
    steps = _jobs()[job]["steps"]
    restore = next(s for s in steps if _is_apt_restore(s))
    assert not restore.get("fail-on-cache-miss")
    key = restore["with"]["key"]
    assert "runner.os" in key and "pytest-playwright-0.9.0" in key and "hashFiles(" in key


def test_saver_runs_only_on_push_to_main_and_saves_the_same_key():
    jobs = _jobs()
    saver = jobs[SAVER]
    assert saver["if"].strip() == "github.event_name == 'push'"
    triggers = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    on = triggers.get("on", triggers.get(True))
    assert on["push"]["branches"] == ["main"]
    steps = saver["steps"]
    lookup = next(s for s in steps if s.get("uses", "").startswith(RESTORE))
    assert lookup["with"]["lookup-only"] is True
    save = next(s for s in steps if s.get("uses", "").startswith(SAVE))
    assert save["with"]["key"] == lookup["with"]["key"]
    assert "cache-hit != 'true'" in save["if"]
    consumer_key = next(s for s in jobs["e2e"]["steps"] if s.get("uses", "").startswith(RESTORE))[
        "with"
    ]["key"]
    assert consumer_key == lookup["with"]["key"]


def test_saver_installs_the_same_packages_with_timeouts():
    steps = _jobs()[SAVER]["steps"]
    text = "\n".join(s.get("run") or "" for s in steps)
    for pkg in ("libcairo2-dev", "libpango1.0-dev", "pytest-playwright==0.9.0"):
        assert pkg in text
    assert "playwright install --with-deps chromium" in text
    assert "playwright install --with-deps webkit" in text
    for s in steps:
        if "apt-get install" in (s.get("run") or ""):
            assert isinstance(s.get("timeout-minutes"), int)


def test_consumer_timeouts_are_untouched():
    jobs = _jobs()
    assert jobs["axe-a11y"]["timeout-minutes"] == 20
    assert jobs["e2e"]["timeout-minutes"] == 20


def test_every_cache_step_is_pinned_to_the_same_v6_sha():
    """كلُّ استعمالات actions/cache/restore وsave ترفع معاً: لا يبقى أيُّ مرجعٍ قديم — W-20261120-001."""
    uses = [
        s["uses"]
        for job in _jobs().values()
        for s in job.get("steps", [])
        if s.get("uses", "").startswith(("actions/cache/restore@", "actions/cache/save@"))
    ]
    assert uses, "يجب أن تُوجد استعمالاتُ actions/cache"
    assert set(uses) == {RESTORE, SAVE}
