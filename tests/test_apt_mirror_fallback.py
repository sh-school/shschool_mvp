"""حارسُ الخادم البديل لـapt في الإجراء apt-resilient — W-20261208-006.

حين يتعطّل الخادمُ الإقليميّ (us-west-2.ec2.archive.ubuntu.com) تنتهي مهلُ التثبيت، لأنّ كلّ المحاولات على الخادم نفسه.
يحوّل mirror_fallback.sh مصادرَ archive.ubuntu.com إلى قائمة mirror+file: الخادمُ الحاليّ أولًا ثم archive.ubuntu.com،
مع بقاء security.ubuntu.com. يشغّل الاختبارُ السكربتَ على ملفاتِ مصادرَ نموذجيّةٍ بالصيغتين، ويتحقّق من الترتيب والاحتفاظ
بالجيب الأمنيّ والتشغيلِ المتكرّر، ومن أنّ الإجراءَ ما زال يكتب إعدادَ Retries والمهلة، وأنّ المنطقَ لا يتكرّر في مسارات العمل.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
_ACTION_DIR = _ROOT / ".github" / "actions" / "apt-resilient"
_SCRIPT = _ACTION_DIR / "mirror_fallback.sh"
_BASH = shutil.which("bash")
_ARCHIVE = "http://archive.ubuntu.com/ubuntu/"
_REGIONAL = "http://us-west-2.ec2.archive.ubuntu.com/ubuntu/"

# صيغةُ deb822 كما في ubuntu.sources على noble وما بعده
_DEB822 = f"""\
Types: deb
URIs: {_REGIONAL}
Suites: noble noble-updates noble-backports
Components: main universe restricted multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg

Types: deb
URIs: http://security.ubuntu.com/ubuntu/
Suites: noble-security
Components: main universe restricted multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
"""

# صيغةُ sources.list الكلاسيكيّة مع إصدارٍ آخر (resolute) ومرآةٍ مختلفة
_AZURE = "http://azure.archive.ubuntu.com/ubuntu/"
_CLASSIC = f"""\
deb {_AZURE} resolute main restricted
deb {_AZURE} resolute-updates main restricted
deb http://security.ubuntu.com/ubuntu/ resolute-security main restricted
# deb-src {_AZURE} resolute main
"""


def _run(
    list_file: Path, *sources: Path, mirrors_txt: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """يشغّل السكربت؛ ملفُّ apt-mirrors.txt يُوجَّه إلى مسارٍ مؤقّت فلا يُمسّ ملفُّ النظام الحقيقيّ أبدًا."""
    assert _BASH is not None
    env = {
        **os.environ,
        "APT_MIRRORS_FILE": str(mirrors_txt or list_file.parent / "absent-apt-mirrors.txt"),
    }
    return subprocess.run(
        [_BASH, str(_SCRIPT), str(list_file), *map(str, sources)],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


needs_bash = pytest.mark.skipif(
    _BASH is None or sys.platform == "win32",
    reason="يحتاج bash على Linux (يعمل على runners Ubuntu)",
)


@needs_bash
@pytest.mark.parametrize(
    ("content", "current"),
    [(_DEB822, _REGIONAL), (_CLASSIC, _AZURE)],
    ids=["deb822", "sources.list"],
)
def test_current_host_is_first_and_archive_is_the_fallback(
    tmp_path: Path, content: str, current: str
) -> None:
    src = tmp_path / "ubuntu.sources"
    src.write_text(content, encoding="utf-8")
    list_file = tmp_path / "ci-mirrors.list"

    result = _run(list_file, src)

    assert result.returncode == 0, result.stderr
    mirrors = list_file.read_text(encoding="utf-8").splitlines()
    assert mirrors[0] == current, "الخادمُ الحاليّ يجب أن يُجرَّب أوّلًا"
    assert mirrors[1] == _ARCHIVE, "archive.ubuntu.com احتياطيٌّ بعد الحاليّ"
    assert len(mirrors) == 2, mirrors


@needs_bash
@pytest.mark.parametrize(
    ("content", "release"),
    [(_DEB822, "noble"), (_CLASSIC, "resolute")],
    ids=["deb822-noble", "classic-resolute"],
)
def test_sources_point_to_the_mirror_list_and_keep_security_and_releases(
    tmp_path: Path, content: str, release: str
) -> None:
    src = tmp_path / "sources"
    src.write_text(content, encoding="utf-8")
    list_file = tmp_path / "ci-mirrors.list"

    assert _run(list_file, src).returncode == 0
    rewritten = src.read_text(encoding="utf-8")

    assert f"mirror+file:{list_file}" in rewritten
    assert not re.search(r"archive\.ubuntu\.com", rewritten), "لا يبقى مضيفُ أرشيفٍ مباشرٌ في المصادر"
    assert re.search(
        r"URIs?: http://security\.ubuntu\.com/ubuntu/|deb http://security\.ubuntu\.com/ubuntu/",
        rewritten,
    ), "جيبُ الأمن لا يُمسّ"
    assert release in rewritten, "اسمُ الإصدار لا يُكتب ولا يُحذف"


@needs_bash
def test_rerunning_is_a_no_op(tmp_path: Path) -> None:
    src = tmp_path / "ubuntu.sources"
    src.write_text(_DEB822, encoding="utf-8")
    list_file = tmp_path / "ci-mirrors.list"

    assert _run(list_file, src).returncode == 0
    first_sources = src.read_text(encoding="utf-8")
    first_list = list_file.read_text(encoding="utf-8")

    assert _run(list_file, src).returncode == 0
    assert src.read_text(encoding="utf-8") == first_sources
    assert list_file.read_text(encoding="utf-8") == first_list


@needs_bash
def test_missing_files_and_security_only_sources_change_nothing(tmp_path: Path) -> None:
    security_only = tmp_path / "security.sources"
    security_only.write_text(
        "Types: deb\nURIs: http://security.ubuntu.com/ubuntu/\nSuites: noble-security\n",
        encoding="utf-8",
    )
    list_file = tmp_path / "ci-mirrors.list"

    result = _run(list_file, tmp_path / "absent.list", security_only)

    assert result.returncode == 0, result.stderr
    assert not list_file.exists(), "لا قائمةَ مرايا بلا مصدرِ أرشيفٍ"
    assert re.search(r"security\.ubuntu\.com", security_only.read_text(encoding="utf-8"))


def test_action_keeps_retries_and_timeout_and_calls_the_script() -> None:
    doc = yaml.safe_load((_ACTION_DIR / "action.yml").read_text(encoding="utf-8"))
    steps = doc["runs"]["steps"]
    conf = steps[0]["run"]
    assert "Acquire::Retries" in conf and "Acquire::http::Timeout" in conf
    assert "Acquire::https::Timeout" in conf and "DPkg::Lock::Timeout" in conf

    mirror_steps = [s for s in steps if "mirror_fallback.sh" in s.get("run", "")]
    assert len(mirror_steps) == 1, "خطوةُ مرايا واحدةٌ في الإجراء"
    # المسار عبر متغيّر بيئة لا تضميناً ${{ }} في run (حقن الشيفرة في CodeQL)
    assert "${{" not in mirror_steps[0]["run"]
    assert "github.action_path" in mirror_steps[0]["env"]["ACTION_PATH"]
    assert "${ACTION_PATH}/mirror_fallback.sh" in mirror_steps[0]["run"]
    assert "/etc/apt/ci-mirrors.list" in mirror_steps[0]["run"]
    assert steps.index(mirror_steps[0]) > 0, "بعد كتابةِ إعداد apt"


# W-20261208-007: مصادرُ صورة مشغّل GitHub الحقيقيّة تشير إلى mirror+file ولا يظهر فيها archive.ubuntu.com
_MIRROR_FILE_DEB822 = """\
Types: deb
URIs: mirror+file:/etc/apt/apt-mirrors.txt
Suites: noble noble-updates noble-backports
Components: main universe restricted multiverse

Types: deb
URIs: http://security.ubuntu.com/ubuntu/
Suites: noble-security
Components: main universe restricted multiverse
"""
_REGIONAL_LINE = f"{_REGIONAL}\tpriority:1"


@needs_bash
@pytest.mark.parametrize("trailing_newline", [True, False], ids=["with-newline", "no-newline"])
def test_archive_is_appended_after_the_regional_server_in_apt_mirrors_txt(
    tmp_path: Path, trailing_newline: bool
) -> None:
    mirrors = tmp_path / "apt-mirrors.txt"
    mirrors.write_text(_REGIONAL_LINE + ("\n" if trailing_newline else ""), encoding="utf-8")
    sources = tmp_path / "ubuntu.sources"
    sources.write_text(_MIRROR_FILE_DEB822, encoding="utf-8")

    result = _run(tmp_path / "ci-mirrors.list", sources, mirrors_txt=mirrors)

    assert result.returncode == 0, result.stderr
    assert mirrors.read_text(encoding="utf-8").splitlines() == [_REGIONAL_LINE, _ARCHIVE]
    # القائمةُ بعد التعديل تُطبع في السجلّ: الإقليميّ ثم archive
    assert result.stdout.index(_REGIONAL) < result.stdout.rindex(_ARCHIVE)
    # مصادرُ mirror+file القائمةُ لا تُمسّ، ولا تُنشأ قائمةٌ ثانية
    assert sources.read_text(encoding="utf-8") == _MIRROR_FILE_DEB822
    assert not (tmp_path / "ci-mirrors.list").exists()


@needs_bash
def test_apt_mirrors_txt_with_archive_already_present_is_unchanged(tmp_path: Path) -> None:
    mirrors = tmp_path / "apt-mirrors.txt"
    original = f"{_REGIONAL_LINE}\n{_ARCHIVE}\tpriority:2\n"
    mirrors.write_text(original, encoding="utf-8")
    sources = tmp_path / "ubuntu.sources"
    sources.write_text(_MIRROR_FILE_DEB822, encoding="utf-8")

    result = _run(tmp_path / "ci-mirrors.list", sources, mirrors_txt=mirrors)

    assert result.returncode == 0, result.stderr
    assert mirrors.read_text(encoding="utf-8") == original
    # تعبيرٌ نمطيّ لا فحصُ نصٍّ جزئيّ لمضيف (CodeQL: py/incomplete-url-substring-sanitization)
    assert re.search(re.escape(_ARCHIVE), result.stdout)


@needs_bash
def test_apt_mirrors_txt_edit_is_idempotent(tmp_path: Path) -> None:
    mirrors = tmp_path / "apt-mirrors.txt"
    mirrors.write_text(_REGIONAL_LINE + "\n", encoding="utf-8")
    sources = tmp_path / "ubuntu.sources"
    sources.write_text(_MIRROR_FILE_DEB822, encoding="utf-8")

    assert _run(tmp_path / "l", sources, mirrors_txt=mirrors).returncode == 0
    first = mirrors.read_text(encoding="utf-8")
    assert _run(tmp_path / "l", sources, mirrors_txt=mirrors).returncode == 0
    assert mirrors.read_text(encoding="utf-8") == first


@needs_bash
def test_without_apt_mirrors_txt_the_existing_source_logic_still_applies(tmp_path: Path) -> None:
    src = tmp_path / "ubuntu.sources"
    src.write_text(_DEB822, encoding="utf-8")
    list_file = tmp_path / "ci-mirrors.list"

    result = _run(list_file, src, mirrors_txt=tmp_path / "no-such-file.txt")

    assert result.returncode == 0, result.stderr
    assert list_file.read_text(encoding="utf-8").splitlines() == [_REGIONAL, _ARCHIVE]
    assert not (tmp_path / "no-such-file.txt").exists()


_SECURITY = _ROOT / ".github" / "workflows" / "security-scan.yml"
_QUALITY = _ROOT / ".github" / "workflows" / "quality-gate.yml"
_RESTORE = "actions/cache/restore@55cc8345863c7cc4c66a329aec7e433d2d1c52a9"


def _jobs(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]


def _cache_key(workflow: Path, job: str) -> str:
    steps = _jobs(workflow)[job]["steps"]
    restore = next(
        s
        for s in steps
        if s.get("uses", "").startswith(_RESTORE) and "apt-archives" in s["with"]["path"]
    )
    return restore["with"]["key"]


@pytest.mark.parametrize("job", ["pip-audit-pypi", "pip-audit-osv", "django-check"])
def test_security_scan_apt_jobs_restore_debs_before_any_apt_step(job: str) -> None:
    steps = _jobs(_SECURITY)[job]["steps"]

    def first(pred) -> int:
        return next(i for i, s in enumerate(steps) if pred(s))

    conf = first(lambda s: "Dir::Cache::archives" in (s.get("run") or ""))
    restore = first(lambda s: s.get("uses", "").startswith(_RESTORE))
    first_apt = first(
        lambda s: (
            (s.get("uses") or "").endswith("apt-resilient") or "apt-get" in (s.get("run") or "")
        )
    )
    assert conf < restore < first_apt, (job, conf, restore, first_apt)
    run = steps[conf]["run"]
    assert 'APT::Keep-Downloaded-Packages "true"' in run and "/etc/apt/apt.conf.d/" in run
    assert not steps[restore].get("fail-on-cache-miss")
    # المفتاحُ هو مفتاحُ وظيفة الحفظ في quality-gate (تحفظ من push إلى main) فتقرؤه الطلبات
    assert _cache_key(_SECURITY, job) == _cache_key(_QUALITY, "e2e")


def test_quality_gate_cairo_jobs_have_the_deb_cache_and_a_saver_on_push() -> None:
    jobs = _jobs(_QUALITY)
    cairo = [
        name
        for name, job in jobs.items()
        if any("libcairo2-dev" in (s.get("run") or "") for s in job.get("steps", []))
    ]
    assert len(cairo) >= 3, cairo
    for name in cairo:
        if name == "apt-deb-cache-save":
            assert jobs[name]["if"].strip() == "github.event_name == 'push'"
            continue
        assert _cache_key(_QUALITY, name) == _cache_key(_QUALITY, "e2e"), name


def test_the_mirror_logic_lives_only_in_the_action() -> None:
    """منطقُ الخادم البديل في الإجراء وحده، ولا يتكرّر في ملفات مسارات العمل."""
    for path in (_ROOT / ".github" / "workflows").glob("*.yml"):
        text = path.read_text(encoding="utf-8")
        assert "mirror+file" not in text, path.name
        # تعبيرٌ نمطيّ لا فحصُ نصٍّ جزئيّ لمضيف (CodeQL: py/incomplete-url-substring-sanitization)
        assert not re.search(r"archive\.ubuntu\.com", text), path.name
