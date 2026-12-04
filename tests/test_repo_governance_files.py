"""[REP-22] ملفّات حوكمة المستودع: SECURITY.md وCONTRIBUTING.md وقوالب البلاغات.

المستودعُ عامّ، فهذه الملفّات تُقرأ من الغرباء: تُثبِّت هذه الاختباراتُ أن طريقَ الإبلاغ
الأمنيّ الخاصّ موجودٌ ومكتوبٌ، وأن قوالبَ الـissues تُغلق الثغراتَ العامّةَ وتنبّه إلى
عدم إرفاق بيانات حقيقية، وأن لا عنوانَ بريدٍ إلكترونيٍّ يتسرّب إلى أيٍّ منها.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
SECURITY = ROOT / "SECURITY.md"
CONTRIBUTING = ROOT / "CONTRIBUTING.md"
TEMPLATES = ROOT / ".github" / "ISSUE_TEMPLATE"
BUG_REPORT = TEMPLATES / "bug_report.yml"
FEATURE_REQUEST = TEMPLATES / "feature_request.yml"
CONFIG = TEMPLATES / "config.yml"

ADVISORY_URL = "https://github.com/sh-school/shschool_mvp/security/advisories/new"
EMAIL_RE = re.compile(r"\S+@\S+\.\S+")
PRIVACY_PHRASES = ("بيانات حقيقية", "أسماء طلبة", "أرقام شخصية")


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(_text(path))
    assert isinstance(data, dict), f"{path.name}: الجذر ليس قاموساً"
    return data


def _markdown_blocks(template: dict[str, Any]) -> list[str]:
    """نصوصُ عناصر `markdown` في نموذج issue (تنبيه البيانات الشخصية يعيش فيها)."""
    return [
        str(item.get("attributes", {}).get("value", ""))
        for item in template.get("body", [])
        if item.get("type") == "markdown"
    ]


def _fields(template: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """الحقولُ القابلةُ للإدخال مفهرسةً بمعرّفها."""
    return {
        item["id"]: item
        for item in template.get("body", [])
        if item.get("type") != "markdown" and "id" in item
    }


def _required_ids(template: dict[str, Any]) -> set[str]:
    return {
        field_id
        for field_id, item in _fields(template).items()
        if item.get("validations", {}).get("required") is True
    }


def test_all_governance_files_exist() -> None:
    for path in (SECURITY, CONTRIBUTING, BUG_REPORT, FEATURE_REQUEST, CONFIG):
        assert path.is_file(), f"ملفٌّ حوكمةٍ مفقود: {path.relative_to(ROOT).as_posix()}"


def test_issue_templates_are_valid_yaml() -> None:
    """القوالب الثلاثة YAML صالحة تُحمَّل بـsafe_load لا بتخمين."""
    for path in (BUG_REPORT, FEATURE_REQUEST, CONFIG):
        assert isinstance(_yaml(path), dict), path.name


def test_blank_issues_are_disabled_and_security_link_is_offered() -> None:
    """لا issue فارغ، ورابطُ التواصل الوحيد هو الإبلاغ الخاصّ عن الثغرات."""
    config = _yaml(CONFIG)
    assert config.get("blank_issues_enabled") is False
    links = config.get("contact_links", [])
    assert [link["url"] for link in links] == [ADVISORY_URL]
    assert links[0]["name"] == "الإبلاغ عن ثغرة أمنية"


def test_bug_and_feature_templates_carry_the_privacy_warning() -> None:
    """كلُّ نموذجِ بلاغٍ يحوي تنبيه البيانات الشخصية في عنصر markdown."""
    for path in (BUG_REPORT, FEATURE_REQUEST):
        blocks = _markdown_blocks(_yaml(path))
        assert blocks, f"{path.name}: لا عنصرَ markdown للتنبيه"
        warning = "\n".join(blocks)
        for phrase in PRIVACY_PHRASES:
            assert phrase in warning, f"{path.name}: التنبيه يغفل «{phrase}»"


def test_bug_report_required_fields_match_spec() -> None:
    """الصفحة وما حدث وما كان متوقّعًا إلزاميّةٌ؛ وخطوات الإعادة والدور والمتصفّح اختياريّة."""
    template = _yaml(BUG_REPORT)
    assert _required_ids(template) == {"page", "what-happened", "expected"}
    role = _fields(template)["role"]["attributes"]["options"]
    assert role == ["معلم", "منسق", "مشرف", "إداري", "ولي أمر", "طالب", "أخرى"]


def test_feature_request_required_fields_match_spec() -> None:
    """المشكلة والاقتراح إلزاميّان؛ «من يستفيد» اختياريّ."""
    template = _yaml(FEATURE_REQUEST)
    assert _required_ids(template) == {"problem", "proposal"}
    assert "beneficiaries" in _fields(template)


def test_no_email_address_in_governance_files() -> None:
    """لا عنوان بريدٍ إلكترونيٍّ في SECURITY.md وCONTRIBUTING.md والقوالب (المستودع عامّ)."""
    for path in (SECURITY, CONTRIBUTING, BUG_REPORT, FEATURE_REQUEST, CONFIG):
        match = EMAIL_RE.search(_text(path))
        assert match is None, f"{path.name}: عنوانُ بريدٍ في الملفّ"


def test_security_md_links_the_private_advisory_page() -> None:
    """SECURITY.md يحوي رابط الإبلاغ الخاصّ، وهو الطريق الوحيد للبلاغ الأمنيّ."""
    text = _text(SECURITY)
    assert ADVISORY_URL in text
    assert "Report a vulnerability" in text
