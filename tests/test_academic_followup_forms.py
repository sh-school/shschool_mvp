"""متابعةُ الأداء الأكاديميّ: الاستماراتُ الست وصلاحياتُها وبقاءُ الإداريّة (W-20261128-009)."""

import uuid

import pytest
from django.urls import reverse
from django.utils.html import escape

from core.models import Department
from quality import supervisor_followup_selectors as selectors
from quality.models import SupervisorFollowUp
from quality.supervisor_followup_exports import render_sheet_html
from quality.supervisor_followup_indicators import FORMS
from tests.test_staff_followup_forms import _save
from tests.test_supervisor_followup import _member, supervisor, vice

__all__ = ["supervisor", "vice"]  # تركيباتٌ مشتركةٌ من ملفّ الإدخال

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]

#: رمزُ الاستمارة ← (دورُها، عددُ بنودها).
ACADEMIC = {
    "20": ("activities_coordinator", 8),
    "32": ("librarian", 25),
    "33": ("e_projects_coordinator", 13),
    "39": ("lab_technician", 18),
    "40": ("coordinator", 22),
    "43": ("academic_advisor", 6),
}
ADMIN_CODES = [c for c, f in FORMS.items() if f.section == "admin"]


@pytest.fixture
def deputy(school):
    return _member(school, "vice_academic", "نائب أكاديمي اختباري")


@pytest.fixture
def principal(school):
    return _member(school, "principal", "مدير اختباري")


@pytest.fixture
def staff(school):
    return {
        code: _member(school, role, f"موظف أكاديمي اختباري {code}")
        for code, (role, _count) in ACADEMIC.items()
    }


def test_the_six_definitions_follow_their_papers():
    assert [c for c, f in FORMS.items() if f.academic] == list(ACADEMIC)
    assert ADMIN_CODES == ["19", "10", "11", "7", "12", "13", "14", "16"]
    for code, (role, count) in ACADEMIC.items():
        form = FORMS[code]
        assert (form.role, [n for n, _ in form.indicators]) == (role, list(range(1, count + 1)))
        assert not form.has_evidence
    assert [c for c in ACADEMIC if FORMS[c].has_follow_type] == ["20", "40", "43"]
    assert [c for c in ACADEMIC if FORMS[c].has_strengths] == ["32", "39"]
    assert [len(g.items) for g in FORMS["32"].groups] == [12, 9, 4]
    assert [len(g.items) for g in FORMS["33"].groups] == [4, 2, 2, 2, 3]
    assert [len(g.items) for g in FORMS["39"].groups] == [11, 3, 4]
    assert [len(g.items) for g in FORMS["40"].groups] == [4, 4, 3, 5, 6]
    assert FORMS["32"].indicators[13][1] == "تفعيل  الإحاطة الجارية."
    assert FORMS["40"].groups[1].label == "التعليم والتـعلــــــم"
    assert "(IELTS,TOFEL,SAT,ACT)" in FORMS["43"].indicators[2][1]


@pytest.mark.parametrize("code", list(ACADEMIC))
def test_the_principal_and_academic_vice_fill_each_form_and_the_admin_vice_cannot(
    client_as, school, vice, deputy, principal, staff, code
):
    form, person = FORMS[code], staff[code]
    for manager in (deputy, principal):
        client = client_as(manager)
        listing = client.get(reverse("supervisor_followup_list"), {"form": code}).content.decode()
        assert "متابعة الأداء الأكاديمي" in listing and person.full_name in listing
        url = reverse("supervisor_followup_new", args=[person.pk])
        html = client.get(url, {"form": code}).content.decode()
        assert all(escape(text) in html for _n, text in form.indicators)
        assert ('name="follow_type"' in html) is form.has_follow_type
        assert ('name="strengths"' in html) is form.has_strengths
        assert ('name="note_1"' in html) is form.has_notes

    pk = uuid.uuid4()
    assert _save(client_as(deputy), pk, person, code, follow_type="remote").status_code == 302
    row = SupervisorFollowUp.objects.get(pk=pk)
    assert row.follow_type == ("remote" if form.has_follow_type else "")

    # النائبُ الإداريّ محجوبٌ في كلّ مسار، والحصرُ في الخادم
    other = client_as(vice)
    assert other.get(reverse("supervisor_followup_list"), {"form": code}).status_code == 403
    new = reverse("supervisor_followup_new", args=[person.pk])
    assert other.get(new, {"form": code}).status_code == 403
    assert _save(other, uuid.uuid4(), person, code).status_code == 403
    assert _save(other, pk, person, "19").status_code == 403
    for name in ("detail", "edit", "pdf", "pdf_view"):
        assert other.get(reverse(f"supervisor_followup_{name}", args=[pk])).status_code == 403
    assert (
        other.get(reverse("supervisor_followup_pdf", args=[pk]), {"download": "1"}).status_code
        == 403
    )
    for name in ("send", "delete", "acknowledge"):
        assert other.post(reverse(f"supervisor_followup_{name}", args=[pk])).status_code == 403
    assert SupervisorFollowUp.objects.filter(status="saved").count() == 1


@pytest.mark.parametrize("code", ADMIN_CODES)
def test_the_academic_vice_cannot_reach_the_administrative_forms(
    client_as, school, vice, deputy, code
):
    person = _member(school, FORMS[code].role, "موظف إداري اختباري")
    pk = uuid.uuid4()
    assert _save(client_as(vice), pk, person, code).status_code == 302
    other = client_as(deputy)
    assert other.get(reverse("supervisor_followup_list"), {"form": code}).status_code == 403
    new = reverse("supervisor_followup_new", args=[person.pk])
    assert other.get(new, {"form": code}).status_code == 403
    assert _save(other, uuid.uuid4(), person, code).status_code == 403
    assert _save(other, pk, person, "20").status_code == 403
    for name in ("detail", "edit", "pdf", "pdf_view"):
        assert other.get(reverse(f"supervisor_followup_{name}", args=[pk])).status_code == 403
    for name in ("send", "delete"):
        assert other.post(reverse(f"supervisor_followup_{name}", args=[pk])).status_code == 403


def test_the_lists_stay_separate_and_each_vice_lands_on_own_section(client_as, vice, deputy):
    academic = client_as(deputy).get(reverse("supervisor_followup_list")).content.decode()
    assert "متابعة الأداء الأكاديمي" in academic and "?form=19" not in academic
    admin = client_as(vice).get(reverse("supervisor_followup_list")).content.decode()
    assert "متابعة الأداء الإداري" in admin and "?form=10" in admin
    for code in ACADEMIC:
        assert f"?form={code}" not in admin


@pytest.mark.parametrize("code", list(ACADEMIC))
def test_the_staff_member_reads_only_what_was_sent_and_acknowledges(client_as, deputy, staff, code):
    person, manager = staff[code], client_as(deputy)
    pk = uuid.uuid4()
    _save(manager, pk, person, code)
    detail = reverse("supervisor_followup_detail", args=[pk])
    own = client_as(person)
    assert own.get(detail).status_code == 403  # محفوظةٌ لم تُرسل
    assert detail not in own.get(reverse("supervisor_followup_list")).content.decode()
    client_as(deputy).post(reverse("supervisor_followup_send", args=[pk]))
    own = client_as(person)
    assert own.get(detail).status_code == 200
    assert detail in own.get(reverse("supervisor_followup_list")).content.decode()
    assert _save(own, uuid.uuid4(), person, code).status_code == 403
    colleague = staff["20" if code != "20" else "43"]
    assert client_as(colleague).get(detail).status_code == 403
    client_as(person).post(reverse("supervisor_followup_acknowledge", args=[pk]))
    assert SupervisorFollowUp.objects.get(pk=pk).status == "acknowledged"


def test_the_coordinator_sheet_prints_the_department_of_this_school(
    client_as, school, deputy, staff
):
    person = staff["40"]
    department = Department.objects.create(school=school, name="قسم اختباري", code="test")
    person.memberships.filter(school=school).update(department_obj=department)
    pk = uuid.uuid4()
    _save(client_as(deputy), pk, person, "40", follow_type="field", note_1="لا تحفظ")
    row = selectors.get_follow_up(school, pk)
    assert row.scores.get(indicator_no=1).note == ""
    html = render_sheet_html(school, row)
    assert "القسم</th><td data-mid>قسم اختباري</td>" in html
    assert "العام الأكاديمي" not in html and 'id="sign"' not in html


@pytest.mark.parametrize("code", list(ACADEMIC))
def test_the_sheet_matches_its_paper_and_fits_its_pages(client_as, school, deputy, staff, code):
    from weasyprint import HTML

    from core.pdf_utils import _inject_fonts

    pk, form = uuid.uuid4(), FORMS[code]
    ratings = {f"rating_{n}": "not_measured" for n, _text in form.indicators}
    _save(client_as(deputy), pk, staff[code], code, **ratings)
    html = render_sheet_html(school, selectors.get_follow_up(school, pk))
    body = html[html.index('<div id="sheet19">') :]
    who = f"اسم {form.staff_noun}</th>"
    order = [f"{form.title}</h1>"]
    if code in ("20", "39", "40", "43"):
        order.append(who)
    order += ["متابعة التوصيات السابقة</th>", "متابعة الغياب والاستئذان والتأخير الصباحي</th>"]
    if code in ("32", "33"):
        order.append(who)
    order.append(f"{form.text_header}</th>")
    if form.has_strengths:
        order += ["جوانب القوة</th>", f"{form.improvements_title}</th>"]
    if code != "20":  # ورقةُ 20 بلا توصيات ما لم تُكتب
        order.append(f">{form.recommendations_title}</th>")
    if form.sign_staff:
        order += [f"{form.sign_staff}</th>", f"{form.sign_follower}</th>"]
    if form.footnote:
        order.append(escape(form.footnote))
    positions = [body.index(text) for text in order]
    assert positions == sorted(positions)
    assert ("نوع المتابعة</th>" in body) is form.has_follow_type
    assert ("جوانب القوة" in body) is form.has_strengths
    if code == "20":
        assert ">التوصيات</th>" not in body
    assert all(escape(text) in body for _n, text in form.indicators)
    assert all(escape(g.label) in body and escape(g.goal) in body for g in form.groups)
    assert f"نموذج {code}</div>" in html and school.name in html and "Choose an item" not in html
    pages = HTML(string=_inject_fonts(html)).render().pages
    assert len(pages) <= (2 if code in ("32", "40") else 1)
    assert pages[0].height > pages[0].width


def test_form_20_prints_written_recommendations(client_as, school, deputy, staff):
    pk = uuid.uuid4()
    _save(client_as(deputy), pk, staff["20"], "20", recs=[(str(uuid.uuid4()), "توصية اختبارية")])
    html = render_sheet_html(school, selectors.get_follow_up(school, pk))
    assert ">التوصيات</th>" in html and "توصية اختبارية" in html
