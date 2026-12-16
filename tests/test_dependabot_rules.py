"""حارسُ قواعد Dependabot لبيئة pip في .github/dependabot.yml (W-20261216-001).

الخلل الذي يمنعه: كلّ أسبوع كان Dependabot يفتح طلبين لا يخضرّان:
1) sentry-sdk 3.x: الإصدار 3 حذف send_default_pii فيسقط sentry_sdk.init في الإنتاج. القاعدةُ
   تستبعد كلَّ إصدارٍ من 3 فما فوق، لا إصداراً بعينه، فتبقى ترقياتُ 2.x مسموحة.
2) cryptography 51 وحدها: pyOpenSSL 26.4.0 تشترط cryptography<51 فيفشل التثبيت. الحلّ أن تُرقّى
   الحزمتان معاً في مجموعةٍ واحدةٍ بلا تقييد بنوع الإصدار، وتسبق python-patch-minor التي كانت تلتقطهما.

الاختبار يقرأ الملفّ بـyaml لا نصّاً، فلا يتعطّل بتغيير تنسيقٍ لا يغيّر المعنى.
"""

import fnmatch
from pathlib import Path

import yaml

DEPENDABOT = Path(__file__).resolve().parent.parent / ".github" / "dependabot.yml"


def _pip_update() -> dict:
    """يُرجع قسم بيئة pip من dependabot.yml."""
    config = yaml.safe_load(DEPENDABOT.read_text(encoding="utf-8"))
    for update in config["updates"]:
        if update.get("package-ecosystem") == "pip":
            return update
    raise AssertionError("قسمُ pip غائبٌ من dependabot.yml")


def _groups_in_order() -> list[tuple[str, dict]]:
    """المجموعات بترتيبها في الملفّ؛ أوّلُ مطابقةٍ تكسب، فالترتيب جزءٌ من الحكم."""
    return list(_pip_update()["groups"].items())


def _first_group_for(name: str) -> str:
    """اسمُ أوّل مجموعةٍ تطابق الحزمة `name` بحسب ترتيب الملفّ (كما يفعل Dependabot)."""
    for group_name, group in _groups_in_order():
        if any(fnmatch.fnmatch(name.lower(), p.lower()) for p in group.get("patterns", [])):
            return group_name
    raise AssertionError(f"لا مجموعةَ تطابق {name}")


def test_crypto_group_holds_cryptography_and_pyopenssl_together() -> None:
    """cryptography وpyOpenSSL في مجموعةٍ واحدة، فلا تُرقّى إحداهما وحدَها فيسقط التثبيت."""
    crypto = [
        name
        for name, group in _groups_in_order()
        if {"cryptography", "pyOpenSSL"} <= set(group.get("patterns", []))
    ]
    assert len(crypto) == 1, f"يجب أن تكون الحزمتان في مجموعةٍ واحدة، وجدتُ {crypto}"


def test_crypto_group_has_no_update_types_restriction() -> None:
    """المجموعة بلا update-types: ترقيةُ cryptography إلى 51 (major) تدخل الطلب نفسه."""
    group_name = _first_group_for("cryptography")
    group = dict(_groups_in_order())[group_name]
    assert "update-types" not in group, "تقييدُ النوع يُبعد ترقيةَ cryptography الرئيسيّة عن pyOpenSSL"


def test_crypto_group_precedes_python_patch_minor() -> None:
    """أوّلُ مجموعةٍ تطابق الحزمتين هي crypto، لا python-patch-minor الأعمّ."""
    assert _first_group_for("cryptography") == "crypto"
    assert _first_group_for("pyOpenSSL") == "crypto"
    names = [name for name, _ in _groups_in_order()]
    assert names.index("crypto") < names.index("python-patch-minor")


def test_sentry_sdk_ignored_from_major_3_not_wholly() -> None:
    """sentry-sdk متجاهَلٌ من 3 فما فوق، لا كليًّا: قيدُ versions وحده بلا update-types."""
    entries = [
        entry
        for entry in _pip_update().get("ignore", [])
        if entry.get("dependency-name", "").startswith("sentry-sdk")
    ]
    assert len(entries) == 1, f"يجب أن يوجد استثناءٌ واحدٌ لـsentry-sdk، وجدتُ {entries}"
    entry = entries[0]
    assert entry["versions"] == [">=3"]
    assert "update-types" not in entry, "الاستثناءُ الكليّ يُسقط ترقياتِ 2.x معه"


def _independent_group_patterns() -> set[str]:
    """اتحادُ patterns كلّ مجموعةٍ في قسم pip ما عدا python-patch-minor: حزمُ الطلبات المستقلّة."""
    patterns: set[str] = set()
    for name, group in _groups_in_order():
        if name != "python-patch-minor":
            patterns.update(group.get("patterns", []))
    return patterns


def test_python_patch_minor_excludes_exactly_independent_groups() -> None:
    """exclude-patterns في python-patch-minor تساوي اتحادَ patterns المجموعات الأخرى، فلا تُنسى مجموعةٌ مستقلّة."""
    group = dict(_groups_in_order())["python-patch-minor"]
    assert set(group.get("exclude-patterns", [])) == _independent_group_patterns()


def test_python_patch_minor_keeps_playwright_plugins_eligible() -> None:
    """axe-playwright-python وpytest-playwright ليستا مستثناتين: لا تطابقهما exclude-patterns."""
    group = dict(_groups_in_order())["python-patch-minor"]
    excluded = group.get("exclude-patterns", [])
    for name in ("axe-playwright-python", "pytest-playwright"):
        assert not any(
            fnmatch.fnmatch(name.lower(), p.lower()) for p in excluded
        ), f"{name} مستثنى خطأً"
