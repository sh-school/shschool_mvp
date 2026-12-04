"""حارسُ تصليب النسخ الاحتياطي REP-15 بقراءة YAML دون شبكة ولا قاعدة بيانات.

الوظيفتان تعملان في البيئة `backup`، والحارسُ الأوّلُ يمنع غيرَ main قبل أيّ سرّ، ورابطُ القاعدة يقدّم دورَ القراءة فقط،
والاستعادةُ لا تطبع مخرجاتِ psql إلى السجلّ.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

_ROOT = Path(__file__).resolve().parent.parent
_WORKFLOWS = _ROOT / ".github" / "workflows"
_BACKUP = "backup.yml"
_DRILL = "backup-restore-test.yml"
_GUARD_REF = "refs/heads/main"
_JOBS = [(_BACKUP, "backup"), (_DRILL, "restore-drill")]


def _load(name: str) -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load((_WORKFLOWS / name).read_text(encoding="utf-8"))
    return doc


def _steps(name: str, job: str) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = _load(name)["jobs"][job].get("steps") or []
    return steps


def _uses_secrets(step: dict[str, Any]) -> bool:
    return "secrets." in str(step)


def test_both_jobs_run_in_the_backup_environment() -> None:
    for name, job in _JOBS:
        assert _load(name)["jobs"][job].get("environment") == "backup", f"{name}:{job}"


def test_main_guard_is_the_first_step_and_precedes_every_secret() -> None:
    for name, job in _JOBS:
        steps = _steps(name, job)
        guard_run = steps[0].get("run") or ""
        assert _GUARD_REF in guard_run and "::error::" in guard_run, f"{name}: الحارسُ ليس أوّلَ خطوة"
        assert "النسخ لا يُشغَّل إلا من main" in guard_run, name
        secret_steps = [i for i, s in enumerate(steps) if _uses_secrets(s)]
        assert secret_steps, f"{name}: لا خطوةَ تقرأ سرّاً — الحارسُ بلا معنى"
        assert min(secret_steps) > 0, f"{name}: خطوةٌ تقرأ سرّاً قبل الحارس"


def test_backup_prefers_the_read_only_url_over_the_public_one() -> None:
    steps = _steps(_BACKUP, "backup")
    dump = next(s for s in steps if "pg_dump" in (s.get("run") or ""))
    assert (
        dump["env"]["DATABASE_URL"]
        == "${{ secrets.DATABASE_BACKUP_URL || secrets.DATABASE_PUBLIC_URL }}"
    )


def test_backup_summary_reports_read_only_role_without_any_value() -> None:
    text = (_WORKFLOWS / _BACKUP).read_text(encoding="utf-8")
    assert "دور قراءة فقط: " in text
    summary = next(s for s in _steps(_BACKUP, "backup") if s.get("name") == "ملخّص")
    assert 'LABEL="نعم"' in summary["run"] and 'LABEL="لا"' in summary["run"]
    # لا قيمةَ سرّيةً في الملف: لا رابطَ قاعدةٍ مكتوباً بمضيفٍ أو كلمةِ مرور
    assert "postgresql://" not in text and "postgres://" not in text


def test_restore_step_routes_psql_output_to_a_file_and_prints_only_error_count() -> None:
    steps = _steps(_DRILL, "restore-drill")
    restore = next(s for s in steps if "--file restore.sql" in (s.get("run") or ""))
    run = restore["run"]
    assert '> "$LOG" 2>&1' in run, "مخرجاتُ psql يجب أن تذهب إلى ملفٍّ لا إلى السجلّ"
    assert "/dev/null" not in run
    assert "grep -c '^ERROR'" in run, "يُطبع عدّاد ERROR فقط"
    assert "tee" not in run, "لا يُنسخ السجلُّ إلى الخرج"
    assert 'rm -f "$LOG"' in run, "الملفُّ المؤقّت يُحذف"


def test_restore_step_still_exits_nonzero_when_psql_fails() -> None:
    steps = _steps(_DRILL, "restore-drill")
    restore = next(s for s in steps if "--file restore.sql" in (s.get("run") or ""))
    assert '"$RC" -eq 0' in restore["run"]


def test_the_hardening_doc_is_linked_from_railway_backup() -> None:
    railway = (_ROOT / "docs" / "deployment" / "railway_backup.md").read_text(encoding="utf-8")
    assert "backup_hardening.md" in railway


def test_the_hardening_doc_lists_owner_steps_in_order_without_secret_values() -> None:
    doc = (_ROOT / "docs" / "deployment" / "backup_hardening.md").read_text(encoding="utf-8")
    markers = [
        "pg_read_all_data",
        "DATABASE_BACKUP_URL",
        "BACKUP_PASSPHRASE",
        "دور قراءة فقط: نعم",
        "grep -rn",
    ]
    positions = [doc.index(m) for m in markers]
    assert positions == sorted(positions), "ترتيبُ خطوات المالك مخالف"
    assert "postgresql://" not in doc and "postgres://" not in doc
    assert "لا يُحذف شيء" in doc
