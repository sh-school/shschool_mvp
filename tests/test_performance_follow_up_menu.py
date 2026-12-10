"""تبويب «متابعة الأداء المدرسي» في القائمة الرئيسية: أقسامٌ وبنودٌ للعرض فقط (W-20261124-005)."""

import pathlib
import re

from tests.css_source import read_css

BASE_HTML = pathlib.Path("templates/base/base.html").read_text(encoding="utf-8")
CSS = read_css()
ROLE_GUARD = 'role == "principal" or role == "vice_academic" or role == "vice_admin"'


def _menu() -> str:
    start = BASE_HTML.index('<div class="sd-menu sd-menu--cols-3" id="m-performance-follow-up"')
    # إغلاقُ حارس الدور في أوّل سطرٍ خاصٍّ به (شرطُ رابط «الإشراف الإداري» داخل سطرِه).
    return BASE_HTML[start : BASE_HTML.index("\n{% endif %}", start)]


def test_the_tab_button_follows_the_menu_button_pattern_and_is_role_gated():
    button = re.search(
        r'<button type="button" class="nb" id="btn-performance-follow-up".*?</button>',
        BASE_HTML,
        re.S,
    )
    assert button, 'زرُّ التبويب مفقود (وبـ type="button" كي لا يُرسل نموذجًا)'
    text = button.group(0)
    for part in (
        'data-sd="m-performance-follow-up"',
        'aria-expanded="false"',
        'aria-controls="m-performance-follow-up"',
        'class="chv"',
        '{% icon "trend" %}',
    ):
        assert part in text
    guard = BASE_HTML.rindex("{% if ", 0, button.start())
    assert ROLE_GUARD in BASE_HTML[guard : button.start()]
    assert "is_admin_role" not in BASE_HTML[guard : button.start()]


def test_the_menu_is_gated_by_the_same_roles():
    start = BASE_HTML.index('id="m-performance-follow-up"')
    assert ROLE_GUARD in BASE_HTML[BASE_HTML.rindex("{% if ", 0, start) : start]


def test_the_menu_lists_the_three_sections_and_two_direct_items_in_order():
    menu = _menu()
    labels = re.findall(r'<div class="sd-label">(.*?)</div>', menu)
    assert labels == ["القيادة العليا", "الكادر الأكاديمي", "الكادر الإداري"]
    items = re.findall(r'role="menuitem" aria-disabled="true">(.*?)<span', menu)
    assert items == [
        "الزيارات الصفية",
        "البحث العلمي",
        "الحصص التبادلية",
        "الحصص المكتبية",
        "حصص المختبرات",
    ]
    assert menu.rindex("الخطط المدرسية") > menu.rindex("فني تقنية المعلومات")
    # «الأقسام الإدارية» حُذف من القائمة كلّها (أمر المالك 2026-12-03، استكمالًا لحذفه من «الكادر الإداري»)
    assert menu.count("الأقسام الإدارية") == 0


def test_only_the_ready_follow_up_forms_are_gated_links_and_the_rest_say_they_are_coming():
    menu = _menu()
    # كلُّ رابطٍ مخفيٌّ عن نائب القسم الآخر (والحصرُ الفعليُّ في الخادم).
    academic = (
        ("?form=43", "الإرشاد الأكاديمي"),
        ("?form=32", "مصادر التعلم"),
        ("?form=33", "التعليم الإلكتروني"),
        ("?form=40", "منسقو الأقسام"),
        ("?form=20", "الأنشطة المدرسية"),
        ("?form=39", "محضرو المختبرات"),
    )
    administrative = (
        ("?form=10", "الاجتماعي"),
        ("?form=11", "النفسي"),
        ("?form=13", "منسق شؤون الطلاب"),
        ("", "الإشراف الإداري"),
        ("?form=16", "ملاحظو الباصات"),
        ("?form=12", "الاستقبال"),
        ("?form=7", "أمين المخزن"),
        ("?form=14", "فني تقنية المعلومات"),
    )
    links = [
        '{% if role != "' + hidden + '" and request.user|can_open:"supervisor_followup_list" %}'
        "<a href=\"{% url 'supervisor_followup_list' %}" + query + '" '
        'role="menuitem">' + label + "</a>{% endif %}"
        for hidden, items in (("vice_admin", academic), ("vice_academic", administrative))
        for query, label in items
    ]
    assert all(menu.count(link) == 1 for link in links)
    leadership = [
        '{% if request.user|can_open:"supervisor_followup_list" %}'
        "<a href=\"{% url 'supervisor_followup_list' %}?form=" + code + '" '
        'role="menuitem">' + label + "</a>{% endif %}"
        for code, label in (("28", "النائب الإداري"), ("41", "النائب الأكاديمي"))
    ]
    assert all(menu.count(link) == 1 for link in leadership)
    # القسمُ كلُّه (العنوانُ والبندان) خلف قدرة المدير
    guard = menu.index('{% if request.user|has_capability:"quality.leadership_followup" %}')
    assert guard < menu.index("القيادة العليا") < menu.index(leadership[0])
    # 18 رابطًا سابقًا + «بحث بالمسمى الوظيفي» (W-20261210-003)
    assert menu.count("<a ") == 19 and menu.count("href") == 19 and "onclick" not in menu
    assert "style=" not in menu
    assert menu.count('<span class="sr-only"> — قريبًا</span>') == 5
    # ترتيبُ الروابط كترتيب البنود التي حلّت محلَّها
    positions = [menu.index(link) for link in links]
    assert positions == sorted(positions)


def test_the_school_plans_item_is_one_gated_link():
    link = (
        '{% if request.user|can_open:"school_plans_board" %}'
        '<a href="{% url \'school_plans_board\' %}" role="menuitem">الخطط المدرسية</a>{% endif %}'
    )
    assert _menu().count(link) == 1


def test_the_ministry_follow_ups_item_is_one_gated_link():
    link = (
        '{% if request.user|can_open:"ministry_followups_board" %}'
        '<a href="{% url \'ministry_followups_board\' %}" role="menuitem">متابعات الوزارة</a>{% endif %}'
    )
    assert _menu().count(link) == 1


def test_the_display_only_style_is_defined_with_tokens_and_logical_properties():
    block = re.search(r"\.sd-item-soon \{(.*?)\}", CSS, re.S)
    assert block, "تنسيقُ البند النصّيّ غير معرَّف"
    assert "px" not in block.group(1)
    assert "cursor: default" in block.group(1)
    assert "left" not in block.group(1) and "right" not in block.group(1)
    assert ".sd-section--wide" in CSS
