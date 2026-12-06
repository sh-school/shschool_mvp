"""حارسُ تصليب النسخ الاحتياطي REP-15 (المرحلتان) بقراءة YAML دون شبكة ولا قاعدة بيانات.

الوظيفتان تعملان في البيئة `backup`، والحارسُ الأوّلُ يمنع غيرَ main قبل أيّ سرّ. النسخُ يقرأ دورَ القراءة فقط
وينتهي بفشلٍ صريح إن غابت وجهتُه R2 أو رابطُ القراءة، والاستعادةُ لا تطبع مخرجاتِ psql ولا تُنزِّل artifact.
أيضاً: قياسُ RK10 (`scripts/measure_rk10.py`) يُختبر بمدخلاتٍ ثابتةٍ دون شبكة.
"""

from __future__ import annotations

import importlib.util
import types
from pathlib import Path
from typing import Any

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
_WORKFLOWS = _ROOT / ".github" / "workflows"
_BACKUP = "backup.yml"
_DRILL = "backup-restore-test.yml"
_GUARD_REF = "refs/heads/main"
_JOBS = [(_BACKUP, "backup"), (_DRILL, "restore-drill")]
#: أسماءُ أسرار النسخ كما في مواصفة REP-15 (الأسماءُ المحدّدة والبادئات)
_NAME_TOKENS = (
    "BACKUP_PASSPHRASE",
    "DATABASE_PUBLIC_URL",
    "DATABASE_BACKUP_URL",
    "R2_",
    "RAILWAY_BACKUP_S3_",
)

_MEASURE_SPEC = importlib.util.spec_from_file_location(
    "measure_rk10", _ROOT / "scripts" / "measure_rk10.py"
)
measure = importlib.util.module_from_spec(_MEASURE_SPEC)  # type: ignore[arg-type]
_MEASURE_SPEC.loader.exec_module(measure)  # type: ignore[union-attr]


def _load(name: str) -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load((_WORKFLOWS / name).read_text(encoding="utf-8"))
    return doc


def _steps(name: str, job: str) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = _load(name)["jobs"][job].get("steps") or []
    return steps


def _uses_secrets(step: dict[str, Any]) -> bool:
    return "secrets." in str(step)


def _step_named(steps: list[dict[str, Any]], name: str) -> dict[str, Any]:
    return next(s for s in steps if s.get("name") == name)


def _step_with_id(steps: list[dict[str, Any]], step_id: str) -> dict[str, Any]:
    return next(s for s in steps if s.get("id") == step_id)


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


def test_backup_never_reads_public_url_nor_uploads_artifact() -> None:
    text = (_WORKFLOWS / _BACKUP).read_text(encoding="utf-8")
    assert "DATABASE_PUBLIC_URL" not in text
    assert "upload-artifact" not in text


def test_backup_fails_explicitly_before_pg_dump_when_destinations_missing() -> None:
    steps = _steps(_BACKUP, "backup")
    prep = _step_with_id(steps, "prep")
    # خطوةُ التحضير تفحص R2 (المفتاحُ والحاويةُ) وتخرج بخطأٍ صريح قبل أيّ pg_dump
    assert prep["env"]["R2_KEY_ID"] == "${{ secrets.R2_ACCESS_KEY_ID }}"
    assert prep["env"]["R2_BUCKET_NAME"] == "${{ secrets.R2_BUCKET }}"
    assert "::error::" in prep["run"] and "exit 1" in prep["run"]
    dump_index = next(
        i for i, s in enumerate(steps) if "pg_dump --no-owner" in (s.get("run") or "")
    )
    assert steps.index(prep) < dump_index, "التحضيرُ يسبق pg_dump"
    # خطوةُ pg_dump تفحص رابط القراءة قبل أيّ تشغيل لـpg_dump
    dump_run = steps[dump_index]["run"]
    before_dump = dump_run[: dump_run.index("pg_dump --no-owner")]
    assert (
        "DATABASE_BACKUP_URL" in before_dump
        and "::error::" in before_dump
        and "exit 1" in before_dump
    )
    assert dump_run.index("DATABASE_BACKUP_URL") < dump_run.index("pg_dump --no-owner")


def test_backup_summary_reports_read_only_role_without_any_value() -> None:
    text = (_WORKFLOWS / _BACKUP).read_text(encoding="utf-8")
    summary = _step_named(_steps(_BACKUP, "backup"), "ملخّص")
    assert "- دور قراءة فقط: نعم" in summary["run"]
    assert "LABEL" not in summary["run"], "لم يعد الملخّص يحسب الدورَ — غيابُه فشلٌ"
    # لا قيمةَ سرّيةً في الملف: لا رابطَ قاعدةٍ مكتوباً بمضيفٍ أو كلمةِ مرور
    assert "postgresql://" not in text and "postgres://" not in text


def test_restore_drill_has_no_artifact_download_and_read_only_permissions() -> None:
    text = (_WORKFLOWS / _DRILL).read_text(encoding="utf-8")
    assert "download-artifact" not in text
    assert "upload-artifact" not in text
    assert _load(_DRILL)["permissions"] == {"contents": "read"}


def test_restore_drill_fails_explicitly_when_both_destinations_missing() -> None:
    prep = _step_with_id(_steps(_DRILL, "restore-drill"), "prep")
    assert "::error::" in prep["run"]
    assert 'if [ "$R2" != true ] && [ "$RW" != true ]; then' in prep["run"]


def test_no_other_workflow_mentions_backup_secret_names() -> None:
    others = [p for pattern in ("*.yml", "*.yaml") for p in _WORKFLOWS.glob(pattern)]
    for path in sorted(others):
        if path.name in {_BACKUP, _DRILL}:
            continue
        text = path.read_text(encoding="utf-8")
        hits = [token for token in _NAME_TOKENS if token in text]
        assert not hits, f"{path.name} يذكر أسماء النسخ: {hits}"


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
        "rolsuper",
        "BYPASSRLS",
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
    # القسمُ «ج» بعد الخطوة الخامسة: حذفُ الأسرار ثمّ القياس ثمّ اختبارُ الرفض
    section_c = doc.index("## ج.")
    assert section_c > positions[-1]
    assert doc.index("measure_rk10.py", section_c) > section_c
    assert "gh workflow run backup.yml --ref" in doc[section_c:]


# ── قياسُ RK10 بمدخلاتٍ ثابتة (دون شبكة) ─────────────────────────────────────────────────


def test_backup_names_counts_exact_names_and_prefixes_only() -> None:
    names = [
        "BACKUP_PASSPHRASE",
        "DATABASE_PUBLIC_URL",
        "DATABASE_BACKUP_URL",
        "R2_BUCKET",
        "R2_BUCKET",
        "R2_ENDPOINT",
        "RAILWAY_BACKUP_S3_BUCKET",
        "CLAUDE_TOKEN",
        "DATABASE_URL",
    ]
    assert measure.backup_names(names) == sorted(
        [
            "BACKUP_PASSPHRASE",
            "DATABASE_BACKUP_URL",
            "DATABASE_PUBLIC_URL",
            "R2_BUCKET",
            "R2_ENDPOINT",
            "RAILWAY_BACKUP_S3_BUCKET",
        ]
    )


def test_verdict_counts_repo_and_org_hits_and_needs_zero_plus_sound_policy() -> None:
    assert measure.verdict([], [], True) == (measure.EXIT_OK, 0)
    assert measure.verdict(["R2_BUCKET"], [], True) == (measure.EXIT_FAIL, 1)
    assert measure.verdict([], ["BACKUP_PASSPHRASE"], True) == (measure.EXIT_FAIL, 1)
    assert measure.verdict(["R2_BUCKET"], ["R2_ENDPOINT"], True) == (measure.EXIT_FAIL, 2)
    # صفرٌ بسياسةٍ غير سليمة لا يُعدّ نجاحاً
    assert measure.verdict([], [], False) == (measure.EXIT_FAIL, 0)


def test_org_forbidden_is_unmeasured_not_zero() -> None:
    # رفضُ أسرار المنظّمة (403) يعني «غير مقيس» وخروجاً 3، لا RK10 = 0
    assert measure.verdict([], None, True) == (measure.EXIT_UNMEASURED, None)
    assert measure.EXIT_UNMEASURED == 3


def test_policy_is_sound_only_when_custom_and_main_alone() -> None:
    assert measure.policy_is_sound([("branch", "main")], True) is True
    assert measure.policy_is_sound([("branch", "main"), ("branch", "dev")], True) is False
    assert measure.policy_is_sound([("branch", "main")], False) is False
    assert measure.policy_is_sound([("tag", "main")], True) is False
    assert measure.policy_is_sound([], True) is False


def test_gh_403_maps_to_forbidden_and_other_errors_to_measure_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_run(code: int, stderr: str) -> Any:
        return lambda *a, **k: types.SimpleNamespace(returncode=code, stdout="", stderr=stderr)

    monkeypatch.setattr(
        measure.subprocess, "run", fake_run(1, "gh: Resource not accessible (HTTP 403)")
    )
    with pytest.raises(measure.ForbiddenError):
        measure._gh(["api", "orgs/x/actions/secrets"])
    monkeypatch.setattr(measure.subprocess, "run", fake_run(1, "gh: Not Found (HTTP 404)"))
    with pytest.raises(measure.MeasureError) as info:
        measure._gh(["api", "repos/x/y"])
    assert not isinstance(info.value, measure.ForbiddenError)


def test_org_403_returns_none_so_the_result_is_unmeasured(monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(args: list[str]) -> str:
        raise measure.ForbiddenError("403")

    monkeypatch.setattr(measure, "_gh", denied)
    assert measure._org_entry_names("sh-school") is None


def test_listed_names_paginates_and_asks_gh_for_names_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def fake_gh(args: list[str]) -> str:
        calls.append(args)
        return "R2_BUCKET\nCLAUDE_TOKEN\n"

    monkeypatch.setattr(measure, "_gh", fake_gh)
    assert measure._repo_entry_names("sh-school/x") == ["R2_BUCKET", "CLAUDE_TOKEN"]
    assert "--paginate" in calls[0] and calls[0][-2:] == ["-q", ".secrets[].name"]


def test_measure_with_fixed_inputs_reports_zero_when_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(measure, "_repo_entry_names", lambda repo: ["CLAUDE_TOKEN"])
    monkeypatch.setattr(measure, "_org_entry_names", lambda org: [])
    monkeypatch.setattr(measure, "_backup_env_policy", lambda repo: (True, [("branch", "main")]))
    result = measure._measure("sh-school/shschool_mvp")
    assert result["exit"] == measure.EXIT_OK and result["rk10"] == 0
    assert "RK10 = 0" in measure._line(result)


def test_measure_with_org_403_prints_unmeasured_line(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(measure, "_repo_entry_names", lambda repo: [])
    monkeypatch.setattr(measure, "_org_entry_names", lambda org: None)
    monkeypatch.setattr(measure, "_backup_env_policy", lambda repo: (True, [("branch", "main")]))
    result = measure._measure("sh-school/shschool_mvp")
    assert result["exit"] == measure.EXIT_UNMEASURED and result["rk10"] is None
    assert "غير مقيس" in measure._line(result)


def test_main_returns_3_and_says_unmeasured_when_fetch_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(repo: str) -> dict[str, Any]:
        raise measure.MeasureError("أداةُ gh غير مثبّتة")

    monkeypatch.setattr(measure, "_measure", broken)
    assert measure.main(["--repo", "sh-school/shschool_mvp"]) == 3
    assert "غير مقيس" in capsys.readouterr().out


def test_measure_script_is_read_only() -> None:
    text = (_ROOT / "scripts" / "measure_rk10.py").read_text(encoding="utf-8")
    for word in ("DELETE", "--method", "-X ", "PUT", "POST"):
        assert word not in text, f"measure_rk10 لا يكتب: {word}"


# ── تعليماتُ الاستعادة في الوثيقة: مكانُ أسرار حاوية Railway ─────────────────────────────


def test_railway_backup_doc_puts_container_secrets_in_the_backup_environment() -> None:
    railway = (_ROOT / "docs" / "deployment" / "railway_backup.md").read_text(encoding="utf-8")
    assert "Environments ← backup" in railway
    assert "لا أسرار المستودع" in railway
