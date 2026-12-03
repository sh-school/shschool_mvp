"""استمارتا متابعة النائبين (28 و41): التعريفُ والصلاحياتُ والطباعةُ والقائمة (W-20261203-001)."""

import uuid

import pytest
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from quality import supervisor_followup_selectors as selectors
from quality.models import SupervisorFollowUp
from quality.supervisor_followup_exports import render_sheet_html
from quality.supervisor_followup_indicators import FORMS
from tests.test_staff_followup_forms import _save
from tests.test_supervisor_followup import _member, vice

__all__ = ["vice"]  # تركيبةُ النائب الإداريّ المشتركة

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]


@pytest.fixture
def deputy(school):
    return _member(school, "vice_academic", "نائب أكاديمي اختباري")


@pytest.fixture
def principal(school):
    return _member(school, "principal", "مدير اختباري")


def _url(name: str, pk) -> str:
    return reverse(f"supervisor_followup_{name}", args=[pk])


def test_the_two_definitions_follow_their_papers():
    admin, academic = FORMS["28"], FORMS["41"]
    assert [c for c, f in FORMS.items() if f.section == "leadership"] == ["28", "41"]
    assert (admin.role, academic.role) == ("vice_admin", "vice_academic")
    assert [len(g.items) for g in admin.groups] == [12, 4, 5, 4, 3, 4, 4]
    assert [len(g.items) for g in academic.groups] == [2, 5, 4, 4, 1, 2]
    assert [n for n, _ in admin.indicators] == list(range(1, 37))
    assert [n for n, _ in academic.indicators] == list(range(1, 19))
    cells = selectors.group_cells(admin)
    assert [cells[n]["no"] for n in (1, 12, 13, 17, 33, 36)] == [1, 12, 1, 1, 1, 4]
    assert cells[13]["label"] == "ثانياً: التخطيط" and cells[14]["label"] == ""
    assert not admin.has_strengths and academic.has_strengths
    assert admin.indicators[32][1] == "الحصر المستمر لاحتياجات لإداري المدرسة التدريبية."
    assert academic.indicators[1][1].endswith("والمشاركة الفعالة حلالها.")


@pytest.mark.parametrize("code", ["28", "41"])
def test_the_principal_manages_and_neither_vice_can(client_as, vice, deputy, principal, code):
    person = vice if code == "28" else deputy
    boss = client_as(principal)
    listing = boss.get(reverse("supervisor_followup_list"), {"form": code}).content.decode()
    assert "متابعة أداء القيادة العليا" in listing and person.full_name in listing
    new = reverse("supervisor_followup_new", args=[person.pk])
    assert boss.get(new, {"form": code}).status_code == 200
    pk = uuid.uuid4()
    assert _save(boss, pk, person, code).status_code == 302
    for name in ("detail", "edit", "pdf_view"):
        assert boss.get(_url(name, pk)).status_code == 200

    # المحفوظةُ غيرُ المرسلة لا يقرؤها صاحبُها
    assert client_as(person).get(_url("detail", pk)).status_code == 403

    for user in (vice, deputy):
        client = client_as(user)
        assert client.get(reverse("supervisor_followup_list"), {"form": code}).status_code == 403
        assert client.get(new, {"form": code}).status_code == 403
        assert _save(client, uuid.uuid4(), person, code).status_code == 403
        assert _save(client, pk, person, "19").status_code == 403
        assert client.get(_url("edit", pk)).status_code == 403
        for name in ("send", "delete"):
            assert client.post(_url(name, pk)).status_code == 403
    assert SupervisorFollowUp.objects.get(pk=pk).status == "saved"


@pytest.mark.parametrize("code", ["28", "41"])
def test_each_vice_reads_and_acknowledges_only_the_sent_own_follow_up(
    client_as, vice, deputy, principal, code
):
    own, other = (vice, deputy) if code == "28" else (deputy, vice)
    boss = client_as(principal)
    pk, draft = uuid.uuid4(), uuid.uuid4()
    assert _save(boss, pk, own, code).status_code == 302
    assert boss.post(_url("send", pk)).status_code == 302
    assert _save(boss, draft, own, code, action="draft").status_code == 302

    # النائبُ يدير قسماً آخر ومع ذلك يجد متابعتَه في «متابعاتي»
    client = client_as(own)
    page = client.get(reverse("supervisor_followup_list")).content.decode()
    assert "متابعاتي" in page and _url("detail", pk) in page
    assert _url("detail", draft) not in page
    for name in ("detail", "pdf_view", "pdf"):
        assert client.get(_url(name, draft)).status_code == 403
    detail = client.get(_url("detail", pk))
    # لا رابطَ يردّه بـ403: الرجوعُ ومسارُ التنقّل إلى القائمة بلا وسيط
    assert detail.status_code == 200 and f"?form={code}" not in detail.content.decode()
    assert client.get(_url("pdf_view", pk)).status_code == 200
    assert client.post(_url("acknowledge", pk)).status_code == 302
    assert SupervisorFollowUp.objects.get(pk=pk).status == "acknowledged"

    stranger = client_as(other)
    for name in ("detail", "edit", "pdf", "pdf_view"):
        assert stranger.get(_url(name, pk)).status_code == 403
    assert stranger.get(_url("pdf", pk), {"download": "1"}).status_code == 403
    assert stranger.post(_url("acknowledge", pk)).status_code == 403
    assert (
        _url("detail", pk) not in stranger.get(reverse("supervisor_followup_list")).content.decode()
    )


def test_the_vices_keep_filling_their_own_sections(vice, deputy, principal):
    def codes(user):
        return [c for c, f in FORMS.items() if selectors.can_manage_form(user, f)]

    assert codes(vice) == ["19", "10", "11", "7", "12", "13", "14", "16"]
    assert codes(deputy) == ["20", "32", "33", "39", "40", "43"]
    assert codes(principal) == list(FORMS)


@pytest.mark.parametrize("code", ["28", "41"])
def test_a_vice_never_manages_the_form_about_self_even_if_granted(monkeypatch, vice, deputy, code):
    """تكليفُ النائب بأعباء المدير ينقل القدرة، ولا يفتح له استمارةً عن نفسه."""
    monkeypatch.setattr(selectors, "has_capability", lambda user, key: True)
    own, other = (vice, deputy) if code == "28" else (deputy, vice)
    assert not selectors.can_manage_form(own, FORMS[code])
    assert selectors.can_manage_form(other, FORMS[code])


@pytest.mark.parametrize("code", ["28", "41"])
def test_the_sheet_matches_its_paper_in_at_most_two_pages(
    client_as, school, vice, deputy, principal, code
):
    person, form, pk = (vice if code == "28" else deputy), FORMS[code], uuid.uuid4()
    ratings = {f"rating_{n}": "not_measured" for n, _text in form.indicators}
    _save(client_as(principal), pk, person, code, **ratings)
    html = render_sheet_html(school, selectors.get_follow_up(school, pk))
    body = html[html.index('<div id="head19">') :]
    month = date_format(timezone.localdate(), "F Y")
    assert (f"شهر ({month})" if code == "28" else f"شهر {month}") in body
    assert f"نموذج {code}" in body and form.title in body and "العام الأكاديمي" in body
    assert f"اسم {form.staff_noun}" in body
    assert form.sign_staff in body and form.sign_follower in body
    assert all(text in body for _n, text in form.indicators)
    order = ["متابعة التوصيات السابقة", "متابعة الغياب", f"اسم {form.staff_noun}"]
    order.append(form.indicators[0][1])
    assert [body.index(x) for x in order] == sorted(body.index(x) for x in order)
    assert ("جوانب القوة" in body) is form.has_strengths
    if code == "28":
        assert body.count(">متابعة تنفيذ المهام</th>") == 7
    else:
        assert ">متوفر</th>" in body and 'rowspan="5">المُتابعة والدعم' in body

    weasyprint = pytest.importorskip("weasyprint", exc_type=(ImportError, OSError))
    from core.pdf_utils import _inject_fonts

    assert len(weasyprint.HTML(string=_inject_fonts(html)).render().pages) <= 2


def test_the_sectioned_screens_show_only_the_seven_section_header_rows(client_as, vice, principal):
    boss, pk = client_as(principal), uuid.uuid4()
    assert _save(boss, pk, vice, "28").status_code == 302
    groups = FORMS["28"].groups
    for name in ("edit", "detail"):
        page = boss.get(_url(name, pk)).content.decode()
        start = page.index(groups[0].label)
        table = page[page.rindex("<table", 0, start) : page.index("</table>", start)]
        # لا صفَّ عنوانٍ عامّ فوق المؤشّرات: رؤوسُ الأقسام السبعة وحدَها
        assert "<thead" not in table
        assert table.count(">متابعة تنفيذ المهام</th>") == 7
        assert all(group.label in table for group in groups)


@pytest.mark.parametrize("code", ["28", "41"])
def test_the_printed_date_stays_on_one_line(client_as, school, vice, deputy, principal, code):
    person, pk = (vice if code == "28" else deputy), uuid.uuid4()
    assert _save(client_as(principal), pk, person, code).status_code == 302
    html = render_sheet_html(school, selectors.get_follow_up(school, pk))
    assert "<td data-mid data-date>" in html
    assert f'[data-form="{code}"] #who [data-date]' in html


def test_only_the_principal_sees_the_senior_leadership_menu(client_as, vice, deputy, principal):
    def page(user):
        return client_as(user).get(reverse("supervisor_followup_list")).content.decode()

    html = page(principal)
    assert "?form=28" in html and "?form=41" in html
    for user in (vice, deputy):
        html = page(user)
        assert "?form=28" not in html and "?form=41" not in html
        assert '<div class="sd-label">القيادة العليا</div>' not in html
