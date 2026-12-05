"""حارسُ وسم تعديل البوّابة (`gate` في scripts/ci_sensitive_paths.py) — REP-22.

بلا قاعدةٍ ولا شبكة: git وgh يُستبدلان بدوالّ وهميّة. الوسمُ المعتمد «تعديل-بوابة» وحدَه.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "ci_sensitive_paths_gate", ROOT / "scripts" / "ci_sensitive_paths.py"
)
sp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sp)

REAL = (ROOT / "security" / "sensitive_paths.json").read_text(encoding="utf-8")
OWNER_LABEL = "تعديل-بوابة"
SECURITY_LABEL = "مراجعة-أمنية-إلزامية"


@pytest.fixture(scope="module")
def rules():
    return sp.load_rules(REAL)


@pytest.fixture
def owner_paths(rules):
    return rules[sp._OWNER]["paths"]


def _with_owner(spec: object) -> str:
    """قائمةٌ اصطناعيّةٌ بمفتاحٍ معطوب؛ بقيّةُ المفاتيح كما في الحقيقيّة."""
    data = json.loads(REAL)
    data[sp._OWNER] = spec
    return json.dumps(data, ensure_ascii=False)


class TestOwnerKey:
    def test_real_key_has_label_and_paths(self, rules):
        label, paths = sp.owner_rules(rules)
        assert label == OWNER_LABEL
        for expected in (
            ".github/**",
            "scripts/deploy_window.py",
            "scripts/auto_merge_gate.py",
            "scripts/ci_needs_gate.py",
            "scripts/ci_sensitive_paths.py",
            "security/sensitive_paths.json",
        ):
            assert expected in paths

    @pytest.mark.parametrize(
        "spec",
        [
            "تعديل-بوابة",
            {"paths": [".github/**"]},
            {"label": "", "paths": [".github/**"]},
            {"label": "   ", "paths": [".github/**"]},
            {"label": 5, "paths": [".github/**"]},
            {"label": OWNER_LABEL},
            {"label": OWNER_LABEL, "paths": []},
            {"label": OWNER_LABEL, "paths": "scripts/x.py"},
            {"label": OWNER_LABEL, "paths": ["scripts/x.py", ""]},
            {"label": OWNER_LABEL, "paths": [3]},
        ],
    )
    def test_corrupt_key_fails_loudly(self, spec):
        with pytest.raises(sp.SensitiveConfigError):
            sp.load_rules(_with_owner(spec))

    def test_absent_key_is_ok_for_scan_but_fails_gate(self, rules):
        data = json.loads(REAL)
        del data[sp._OWNER]
        loaded = sp.load_rules(json.dumps(data))
        with pytest.raises(sp.SensitiveConfigError):
            sp.owner_rules(loaded)

    def test_scan_categories_unchanged(self, rules):
        res = sp.scan([".github/workflows/gate-label.yml"], "", rules)
        assert set(res["paths"]) == {"production_config_and_deploy"}
        assert res["content"] == {}


class TestGateDecision:
    def test_no_owner_path_passes(self, owner_paths):
        assert sp.owner_hits(["templates/x.html", "core/models.py"], owner_paths) == []

    def test_touch_without_label_blocks(self, owner_paths):
        touched = sp.owner_hits([".github/workflows/quality-gate.yml"], owner_paths)
        allowed, message = sp.decide_gate(touched, OWNER_LABEL, [])
        assert allowed is False
        assert ".github/workflows/quality-gate.yml" in message
        assert OWNER_LABEL in message

    def test_touch_with_label_passes(self, owner_paths):
        touched = sp.owner_hits(["scripts/deploy_window.py"], owner_paths)
        allowed, message = sp.decide_gate(touched, OWNER_LABEL, ["x", OWNER_LABEL])
        assert allowed is True
        assert "scripts/deploy_window.py" in message

    def test_security_review_label_alone_does_not_suffice(self, owner_paths):
        touched = sp.owner_hits(["security/sensitive_paths.json"], owner_paths)
        allowed, _ = sp.decide_gate(touched, OWNER_LABEL, [SECURITY_LABEL])
        assert allowed is False

    def test_label_match_is_exact(self, owner_paths):
        touched = sp.owner_hits(["scripts/ci_needs_gate.py"], owner_paths)
        allowed, _ = sp.decide_gate(touched, OWNER_LABEL, [OWNER_LABEL + "-x"])
        assert allowed is False

    def test_long_list_is_truncated_in_message(self):
        touched = [f"scripts/deploy_{i}.py" for i in range(10)]
        _, message = sp.decide_gate(touched, OWNER_LABEL, [])
        assert "(+2)" in message


class TestQueueHeadRef:
    @pytest.mark.parametrize(
        ("head_ref", "number"),
        [
            ("gh-readonly-queue/main/pr-123-abcdef", 123),
            ("gh-readonly-queue/main/pr-7-0123", 7),
            ("gh-readonly-queue/main/abc", None),
            ("", None),
        ],
    )
    def test_extracts_number(self, head_ref, number):
        assert sp.queued_pr_number(head_ref) == number

    def test_regex_text_matches_deploy_window(self):
        pattern = r'_QUEUE_PR_RE = re\.compile\(r"([^"]+)"\)'
        ours = re.search(
            pattern, (ROOT / "scripts" / "ci_sensitive_paths.py").read_text(encoding="utf-8")
        )
        theirs = re.search(
            pattern, (ROOT / "scripts" / "deploy_window.py").read_text(encoding="utf-8")
        )
        assert ours and theirs
        assert ours.group(1) == theirs.group(1)


class TestRunGate:
    @pytest.fixture
    def env(self, monkeypatch):
        """git وgh وهميّان: القائمةُ الحقيقيّة، وفرقٌ يُحدَّد لكلّ اختبار، ووسومٌ يُحدَّد لكلّ اختبار."""
        state = {"paths": [], "labels": [], "labels_calls": 0, "labels_error": False}

        def fake_changed(base):
            return list(state["paths"]), ""

        def fake_labels(repo, number):
            state["labels_calls"] += 1
            if state["labels_error"]:
                raise RuntimeError("تعذّر")
            return list(state["labels"])

        monkeypatch.setattr(sp, "read_base_list", lambda base: REAL)
        monkeypatch.setattr(sp, "changed", fake_changed)
        monkeypatch.setattr(sp, "pr_labels", fake_labels)
        return state

    def test_no_touch_passes_without_reading_labels(self, env):
        env["paths"] = ["docs/x.md"]
        assert sp.run_gate("origin/main", 5, None, "o/r") == 0
        assert env["labels_calls"] == 0

    def test_touch_without_label_returns_1(self, env):
        env["paths"] = [".github/workflows/gate-label.yml"]
        env["labels"] = [SECURITY_LABEL]
        assert sp.run_gate("origin/main", 5, None, "o/r") == 1

    def test_touch_with_label_returns_0(self, env):
        env["paths"] = [".github/workflows/gate-label.yml"]
        env["labels"] = [OWNER_LABEL]
        assert sp.run_gate("origin/main", 5, None, "o/r") == 0

    def test_queue_uses_number_from_head_ref(self, env, monkeypatch):
        seen = []
        monkeypatch.setattr(sp, "pr_labels", lambda repo, n: seen.append(n) or [OWNER_LABEL])
        env["paths"] = ["scripts/ci_needs_gate.py"]
        assert sp.run_gate("sha", None, "gh-readonly-queue/main/pr-42-ab", "o/r") == 0
        assert seen == [42]

    def test_queue_without_number_fails_closed(self, env):
        env["paths"] = ["scripts/ci_needs_gate.py"]
        env["labels"] = [OWNER_LABEL]
        assert sp.run_gate("sha", None, "gh-readonly-queue/main/unknown", "o/r") == 1

    def test_label_read_failure_returns_3(self, env):
        env["paths"] = ["scripts/deploy_window.py"]
        env["labels_error"] = True
        assert sp.run_gate("origin/main", 5, None, "o/r") == 3

    def test_corrupt_base_list_returns_2(self, env, monkeypatch):
        monkeypatch.setattr(sp, "read_base_list", lambda base: "{فاسد")
        assert sp.run_gate("origin/main", 5, None, "o/r") == 2

    def test_main_parses_gate_arguments(self, env, monkeypatch):
        env["paths"] = [".github/CODEOWNERS"]
        env["labels"] = [OWNER_LABEL]
        monkeypatch.setattr(
            sys, "argv", ["x", "gate", "--base", "origin/main", "--pr", "9", "--repo", "o/r"]
        )
        assert sp.main() == 0
        monkeypatch.setattr(sys, "argv", ["x", "gate", "--base", "origin/main", "--repo", "o/r"])
        with pytest.raises(SystemExit):
            sp.main()
