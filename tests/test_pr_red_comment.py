"""تعليقُ الأحمر الحقيقيّ (W-20261003-009): الملغى ليس أحمر، تعليقٌ واحدٌ محدَّث، تنقيةُ سطر الخطأ، وشروطُ الوركفلو."""

import importlib.util
import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "ci_pr_red_comment", ROOT / "scripts" / "ci_pr_red_comment.py"
)
pr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pr)

REPO, SHA = "o/r", "a" * 40
BOT = {"login": "github-actions[bot]"}


def cr(name, conclusion="success", status="completed", at="2026-10-20T10:00:00Z", run=1, job=9):
    return {
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "completed_at": at,
        "details_url": f"https://github.com/o/r/actions/runs/{run}/job/{job}",
        "app": {"slug": "github-actions"},
    }


class FakeApi:
    def __init__(self, runs, comments=(), state="open", head=SHA, title="W-20261003-009: x"):
        self.runs, self.comments, self.calls = runs, list(comments), []
        self.pr = {
            "state": state,
            "head": {"sha": head, "ref": "claude/x"},
            "title": title,
            "body": "",
        }

    def __call__(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        if method == "GET" and path.endswith("/pulls/5"):
            return self.pr
        if "/check-runs" in path:
            return {"check_runs": self.runs}
        if path.endswith("/comments?per_page=100"):
            return self.comments
        return None

    def writes(self):
        return [c for c in self.calls if c[0] in ("POST", "PATCH")]


def logs(text="x\tstep\t2026-10-20T10:00:00Z FAILED tests/test_a.py::t - AssertionError"):
    return lambda run_id: text


def test_cancelled_is_not_red_and_superseded_cancel_is_ignored():
    api = FakeApi(
        [
            cr("lint", "cancelled", at="2026-10-20T09:00:00Z"),
            cr("lint", "success", at="2026-10-20T09:30:00Z"),
            cr("tests", "cancelled"),
        ]
    )
    assert "لا شيء" in pr.run(api, logs(), REPO, 5, SHA)
    assert api.writes() == []


def test_real_red_posts_one_comment_with_check_error_and_card():
    api = FakeApi([cr("tests (shard 2)", "failure"), cr("lint", "success")])
    out = pr.run(api, logs(), REPO, 5, SHA)
    assert "نُشر" in out
    method, path, payload = api.writes()[0]
    assert method == "POST" and path.endswith("/issues/5/comments")
    body = payload["body"]
    assert pr.MARKER in body and "tests (shard 2)" in body and "AssertionError" in body
    assert "W-20261003-009" in body and "lint" not in body


def test_second_run_updates_the_same_comment_and_never_duplicates():
    existing = [{"id": 77, "user": BOT, "body": pr.MARKER + "\nقديم"}]
    api = FakeApi([cr("tests", "failure")], comments=existing)
    assert "حُدِّث" in pr.run(api, logs(), REPO, 5, SHA)
    assert [w[0] for w in api.writes()] == ["PATCH"]
    # تكرارُ التشغيل نفسِه بالنصّ نفسِه لا يكتب
    same = FakeApi(
        [cr("tests", "failure")],
        comments=[{"id": 77, "user": BOT, "body": api.writes()[0][2]["body"]}],
    )
    assert "لا تكرار" in pr.run(same, logs(), REPO, 5, SHA)
    assert same.writes() == []


def test_recovery_updates_existing_comment_but_waits_for_pending():
    existing = [{"id": 77, "user": BOT, "body": pr.MARKER + "\n⛔"}]
    green = FakeApi([cr("tests", "success")], comments=existing)
    assert "حُدِّث" in pr.run(green, logs(), REPO, 5, SHA)
    assert "تعافى" in green.writes()[0][2]["body"]
    pending = FakeApi(
        [cr("tests", "success"), cr("e2e", None, status="in_progress")], comments=existing
    )
    assert "قيدَ التشغيل" in pr.run(pending, logs(), REPO, 5, SHA)
    assert pending.writes() == []


def test_closed_pr_and_advanced_head_are_skipped():
    assert "غيرُ مفتوح" in pr.run(
        FakeApi([cr("t", "failure")], state="closed"), logs(), REPO, 5, SHA
    )
    stale = FakeApi([cr("t", "failure")], head="b" * 40)
    assert "تقدّم" in pr.run(stale, logs(), REPO, 5, SHA) and stale.writes() == []


def test_error_text_is_sanitized_as_untrusted_data():
    evil = "x\ts\t2026 error: `rm` @octocat <img src=x> | pwn\x1b[31m"
    api = FakeApi([cr("tests", "failure")])
    pr.run(api, logs(evil), REPO, 5, SHA)
    body = api.writes()[0][2]["body"]
    assert "`rm`" not in body and "<img" not in body and "\x1b" not in body
    assert "@octocat" not in body  # الإشارةُ بحرفٍ صفريّ العرض لا تُنبّه أحداً


def test_workflow_runs_from_base_with_minimal_permissions_and_no_pr_code():
    wf = yaml.safe_load((ROOT / ".github/workflows/pr-red-comment.yml").read_text(encoding="utf-8"))
    assert set(wf[True]) == {"workflow_run"}
    assert wf["permissions"] == {
        "contents": "read",
        "pull-requests": "write",
        "checks": "read",
        "actions": "read",
    }
    job = wf["jobs"]["comment"]
    assert "pull_request" in job["if"]
    checkout = job["steps"][0]
    assert not {"ref", "repository"} & set(
        checkout.get("with", {})
    ), "لا ref لرأس الطلب: يُفحص فرعُ الأساس وحدَه"
    assert checkout["with"]["persist-credentials"] is False


def _workflow_name(filename: str) -> str:
    """اسمُ الوركفلو كما هو مكتوبٌ في `name:` ملفِّه؛ المقارنةُ به لا بنصٍّ منسوخٍ في الاختبار."""
    wf = yaml.safe_load((ROOT / ".github/workflows" / filename).read_text(encoding="utf-8"))
    return wf["name"]


def test_workflow_run_listens_to_all_three_gates_by_their_file_names():
    # بوّابة الجودة + فحص سطر الاعتماد + حارس الوسم: الأخيران يُعاد تشغيلهما وحدهما عند تعديل الوصف أو الوسم
    wf = yaml.safe_load((ROOT / ".github/workflows/pr-red-comment.yml").read_text(encoding="utf-8"))
    assert wf[True]["workflow_run"]["workflows"] == [
        _workflow_name("quality-gate.yml"),
        _workflow_name("pr-approval-head.yml"),
        _workflow_name("gate-label.yml"),
    ]


def test_human_comment_with_marker_is_never_edited():
    human = [{"id": 5, "user": {"login": "attacker"}, "body": pr.MARKER + " x"}]
    api = FakeApi([cr("tests", "failure")], comments=human)
    pr.run(api, logs(), REPO, 5, SHA)
    assert [w[0] for w in api.writes()] == ["POST"]


def test_log_is_read_only_for_own_repo_github_actions_job_and_per_job():
    seen = []

    def reader(job_id):
        seen.append(job_id)
        return f"x	s	2026 error: in job {job_id}"

    foreign = cr("a", "failure")
    foreign["details_url"] = "https://evil.example/o/r/actions/runs/1/job/7"
    other_repo = cr("b", "failure")
    other_repo["details_url"] = "https://github.com/x/y/actions/runs/1/job/8"
    other_app = cr("c", "failure")
    other_app["app"] = {"slug": "evil"}
    api = FakeApi(
        [foreign, other_repo, other_app, cr("d", "failure", job=11), cr("e", "failure", job=12)]
    )
    pr.run(api, reader, REPO, 5, SHA)
    assert seen == ["11", "12"]
    body = api.writes()[0][2]["body"]
    assert "in job 11" in body and "in job 12" in body


def test_check_name_is_inline_code_and_secrets_are_redacted():
    api = FakeApi([cr("[click](https://evil.example)", "failure")])
    url = "postgres://u:S3cr3t@db"  # pragma: allowlist secret
    line = "x	s	2026 error: " + url + " ghp_" + "a" * 24
    pr.run(api, logs(line), REPO, 5, SHA)
    body = api.writes()[0][2]["body"]
    assert "`[click](https://evil.example)`" in body
    assert "S3cr3t" not in body and "ghp_" not in body


# --- مستخرج سطر الخطأ: كتل Run وBOM ورموز الألوان وترتيب الاختيار (مرفق pr_red_extractor_spec.md، الاختبارات 0 إلى 5) ---

ERR_HEAD = "يعدّل بوّابةَ المراجعة"
# بادئة السجلّ: اسم الوظيفة وسطرُ الخطوة وTAB قبل الطابع الزمنيّ (السجلّ الحقيقي)
J = "وسمُ تعديل البوّابة\tمساراتُ البوّابة تحتاج وسمَ المالك\t"
# السجلّ الحقيقي كما هو: أوّل سطر فيه U+FEFF قبل الطابع الزمنيّ، ورموز الألوان بالصيغة الحرفية ^[
ROWS = """﻿2026-12-06T01:57:54.5900860Z ##[group]Run if [ "$EVENT" = "merge_group" ]; then
2026-12-06T01:57:54.5901785Z ^[[36;1mif [ "$EVENT" = "merge_group" ]; then^[[0m
2026-12-06T01:57:54.5902097Z ^[[36;1m  BASE="$BASE_SHA"^[[0m
2026-12-06T01:57:54.5902325Z ^[[36;1melse^[[0m
2026-12-06T01:57:54.5902611Z ^[[36;1m  git fetch --no-tags origin "$BASE_REF"^[[0m
2026-12-06T01:57:54.5902898Z ^[[36;1m  BASE="origin/$BASE_REF"^[[0m
2026-12-06T01:57:54.5903206Z ^[[36;1mfi^[[0m
2026-12-06T01:57:54.5903459Z ^[[36;1m# الأداةُ نفسُها من فرع الأساس لا من رأس الطلب^[[0m
2026-12-06T01:57:54.5903736Z ^[[36;1mTOOL="$(mktemp)"^[[0m
2026-12-06T01:57:54.5904094Z ^[[36;1mif ! git show "$BASE:scripts/ci_sensitive_paths.py" > "$TOOL"; then^[[0m
2026-12-06T01:57:54.5904533Z ^[[36;1m  echo "::error::scripts/ci_sensitive_paths.py غائبةٌ في فرع الأساس"^[[0m
2026-12-06T01:57:54.5904850Z ^[[36;1m  exit 2^[[0m
2026-12-06T01:57:54.5905085Z ^[[36;1mfi^[[0m
2026-12-06T01:57:54.5905312Z ^[[36;1mif [ "$EVENT" = "merge_group" ]; then^[[0m
2026-12-06T01:57:54.5905697Z ^[[36;1m  python3 "$TOOL" gate --base "$BASE" --head-ref "$HEAD_REF" --repo "$REPO"^[[0m
2026-12-06T01:57:54.5906099Z ^[[36;1melse^[[0m
2026-12-06T01:57:54.5906427Z ^[[36;1m  python3 "$TOOL" gate --base "$BASE" --pr "$PR_NUMBER" --repo "$REPO"^[[0m
2026-12-06T01:57:54.5906741Z ^[[36;1mfi^[[0m
2026-12-06T01:57:54.5929337Z shell: /usr/bin/bash -e {0}
2026-12-06T01:57:54.5929645Z env:
2026-12-06T01:57:54.5931935Z   GH_TOKEN: ***
2026-12-06T01:57:54.5932176Z   EVENT: pull_request
2026-12-06T01:57:54.5932461Z   PR_NUMBER: 1619
2026-12-06T01:57:54.5932684Z   BASE_REF: main
2026-12-06T01:57:54.5932911Z   BASE_SHA:
2026-12-06T01:57:54.5933135Z   HEAD_REF:
2026-12-06T01:57:54.5933367Z   REPO: sh-school/shschool_mvp
2026-12-06T01:57:54.5933615Z ##[endgroup]
2026-12-06T01:57:54.7180685Z From https://github.com/sh-school/shschool_mvp
2026-12-06T01:57:54.7181388Z  * branch              main       -> FETCH_HEAD
2026-12-06T01:57:57.2215364Z ##[error]يعدّل بوّابةَ المراجعة (`.github/workflows/backup-restore-test.yml`, `.github/workflows/backup.yml`) ولا يحمل وسم «تعديل-بوابة». الوسمُ يضعه المالك اعتماداً للطلب؛ وسمُ «مراجعة-أمنية-إلزامية» وحدَه لا يكفي.
2026-12-06T01:57:57.2282555Z ##[error]Process completed with exit code 1.
"""
REAL_LOG = "\n".join(J + r for r in ROWS.splitlines())


def _row(text: str, job: str = "وظيفة", step: str = "خطوة") -> str:
    """سطرُ سجلٍّ اصطناعيّ بصيغة `--log-failed`: وظيفة TAB خطوة TAB طابع زمنيّ ثم النصّ."""
    return f"{job}\t{step}\t2026-12-06T01:57:54.5900860Z {text}"


def test_extractor_real_log_fixture_starts_with_real_error():
    assert pr.first_error(REAL_LOG).startswith(ERR_HEAD)
    # بلا سطور ##[error] لا يجوز أن يُلتقط echo من كتلة Run؛ ولو فشل نزع BOM لما عُرفت الكتلة فالتُقط
    no_err = "\n".join(ln for ln in REAL_LOG.splitlines() if "##[error]" not in ln)
    assert pr.first_error(no_err) == ""


def test_extractor_incident_skips_echo_in_run_block_and_picks_error_tag():
    log = "\n".join(
        [
            _row('##[group]Run if [ "$EVENT" = "merge_group" ]; then'),
            _row(
                '^[[36;1m  echo "::error::scripts/ci_sensitive_paths.py غائبةٌ في فرع الأساس"^[[0m'
            ),
            _row("##[endgroup]"),
            _row(
                f"##[error]{ERR_HEAD} (`.github/workflows/backup.yml`) ولا يحمل وسم «تعديل-بوابة»."
            ),
            _row("##[error]Process completed with exit code 1."),
        ]
    )
    out = pr.first_error(log)
    assert out.startswith(ERR_HEAD)
    assert "echo" not in out and "[36;1m" not in out and "##[error]" not in out


def test_extractor_real_esc_byte_gives_same_result_as_caret_form():
    log = "\n".join(
        [
            _row('##[group]Run echo "::error::x"'),
            _row('^[[36;1m  echo "::error::x"^[[0m'),
            _row("##[endgroup]"),
            _row(f"##[error]{ERR_HEAD} للطلب"),
            _row("##[error]Process completed with exit code 1."),
        ]
    )
    assert pr.first_error(log.replace("^[", "\x1b")) == pr.first_error(log)
    assert pr.first_error(log.replace("^[", "\x1b")).startswith(ERR_HEAD)


def test_extractor_outside_run_error_line_beats_exit_code():
    log = "\n".join(
        [
            _row("##[group]Run pytest -q"),
            _row("^[[36;1mpytest error-mode^[[0m"),
            _row("##[endgroup]"),
            _row("FAILED tests/test_x.py::test_y - AssertionError"),
            _row("##[error]Process completed with exit code 1."),
        ]
    )
    assert pr.first_error(log) == "FAILED tests/test_x.py::test_y - AssertionError"


def test_extractor_run_block_only_falls_back_to_exit_code_line():
    log = "\n".join(
        [
            _row("##[group]Run echo error"),
            _row("exit 2"),
            _row("##[endgroup]"),
            _row("##[error]Process completed with exit code 2."),
        ]
    )
    assert pr.first_error(log) == "Process completed with exit code 2."


def test_extractor_non_run_group_is_real_output():
    log = "\n".join(
        [
            _row("##[group]Annotations"),
            _row("Error: boom happened"),
            _row("##[endgroup]"),
            _row("##[error]Process completed with exit code 1."),
        ]
    )
    assert pr.first_error(log) == "Error: boom happened"
