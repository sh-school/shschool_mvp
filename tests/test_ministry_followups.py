"""متابعاتُ الوزارة: القائمةُ والصلاحياتُ والتأخّرُ والحفظُ والملفّات (W-20261204-005)."""

import datetime as dt
import uuid

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from core.models import AuditLog
from notifications.models import InAppNotification
from quality.ministry_followups_catalog import ENTITIES, SUBJECTS
from quality.ministry_followups_selectors import has_pending_recommendations
from quality.models import MinistryFollowUp, MinistryFollowUpAttachment, MinistryRecommendation
from tests.conftest import MembershipFactory, RoleFactory, UserFactory

pytestmark = [pytest.mark.django_db, pytest.mark.pin_clock]


@pytest.fixture(autouse=True)
def _clean_cache():
    cache.clear()
    yield
    cache.clear()


def _member(school, role, name):
    user = UserFactory(full_name=name)
    MembershipFactory(user=user, school=school, role=RoleFactory(school=school, name=role))
    return user


@pytest.fixture
def people(school):
    return {
        "principal": _member(school, "principal", "مدير اختباري"),
        "academic": _member(school, "vice_academic", "نائب أكاديمي اختباري"),
        "admin": _member(school, "vice_admin", "نائب إداري اختباري"),
        "owner": _member(school, "storekeeper", "أمين مخزن اختباري"),
        "other": _member(school, "teacher", "معلم ثان اختباري"),
        "teacher": _member(school, "teacher", "معلم اختباري"),
    }


def _day(offset=0):
    return (timezone.localdate() + dt.timedelta(days=offset)).isoformat()


def _pdf(name="report.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4\n%test\n%%EOF", content_type="application/pdf")


def _data(recs=(), **overrides):
    """`recs`: قوائمُ (معرّف، نص، مسؤول، موعد)."""
    data = {
        "entity_code": "e_learning",
        "subject_code": "",
        "follow_date": _day(),
        "follow_type": "meeting",
        "visitor_name": "زائر وزاري اختباري",
        "visitor_title": "موجّه",
        "topic": "موضوع اختباري",
        "notes_summary": "",
        "rec_id": [r[0] for r in recs],
        "rec_text": [r[1] for r in recs],
        "rec_assignee": [str(r[2].pk) for r in recs],
        "rec_due": [r[3] for r in recs],
    }
    data.update(overrides)
    return data


def _save(client, user, pk=None, recs=(), **overrides):
    client.force_login(user)
    pk = pk or uuid.uuid4()
    return pk, client.post(reverse("ministry_followup_edit", args=[pk]), _data(recs, **overrides))


def _rec(owner, text="توصية سرّية النص", due=7, rec_id=None):
    return (rec_id or str(uuid.uuid4()), text, owner, _day(due))


def test_catalog_matches_the_ministry_list():
    assert [(e.code, e.section) for e in ENTITIES] == [
        ("school_admin_support", "administrative"),
        ("educational_supervision", "academic"),
        ("e_learning", "academic"),
        ("special_education", "academic"),
        ("health_safety", "administrative"),
        ("early_education", "academic"),
        ("activities", "academic"),
        ("student_protection", "administrative"),
        ("learning_resources", "academic"),
        ("information_systems", "administrative"),
    ]
    assert len(SUBJECTS) == 12


@pytest.mark.parametrize(
    ("entity", "subject", "saved"),
    [
        ("educational_supervision", "math", True),
        ("educational_supervision", "", False),
        ("e_learning", "math", False),
        ("e_learning", "", True),
    ],
)
def test_subject_is_required_for_supervision_only(client, people, entity, subject, saved):
    pk, response = _save(client, people["principal"], entity_code=entity, subject_code=subject)
    assert MinistryFollowUp.objects.filter(pk=pk).exists() is saved
    assert response.status_code == (302 if saved else 200)


def test_principal_manages_both_sections(client, people):
    principal = people["principal"]
    for code in ("e_learning", "health_safety"):
        pk, response = _save(client, principal, entity_code=code, recs=[_rec(people["owner"])])
        assert response.status_code == 302
        assert client.get(reverse("ministry_followup_detail", args=[pk])).status_code == 200
        assert client.get(reverse("ministry_followup_edit", args=[pk])).status_code == 200
    body = client.get(reverse("ministry_followups_board")).content.decode()
    assert "إدارة التعليم الإلكتروني" in body and "إدارة الصحة والسلامة" in body
    assert "التربية البدنية" in body
    assert client.get(reverse("ministry_followup_new")).status_code == 200


@pytest.mark.parametrize(
    ("vice", "mine", "other"),
    [("academic", "e_learning", "health_safety"), ("admin", "health_safety", "e_learning")],
)
def test_each_vice_manages_own_section_only(client, people, vice, mine, other):
    principal, user = people["principal"], people[vice]
    client.force_login(principal)
    pk = uuid.uuid4()
    client.post(
        reverse("ministry_followup_edit", args=[pk]),
        _data(entity_code=other, attachments=[_pdf()]),
    )
    attachment = MinistryFollowUpAttachment.objects.get(followup_id=pk)

    client.force_login(user)
    board = client.get(reverse("ministry_followups_board"))
    assert board.status_code == 200
    assert {card["entity"].section for card in board.context["cards"]} == {
        "academic" if vice == "academic" else "administrative"
    }
    assert list(board.context["rows"]) == []
    for name, args in (
        ("ministry_followup_detail", [pk]),
        ("ministry_followup_edit", [pk]),
        ("ministry_followup_download", [pk, attachment.pk]),
    ):
        assert client.get(reverse(name, args=args)).status_code == 403
    assert client.post(reverse("ministry_followup_delete", args=[pk])).status_code == 403
    # تحويلُ متابعة القسم الآخر إلى جهةٍ من قسمه مرفوض، وكذا إنشاءٌ بجهة القسم الآخر.
    assert _save(client, user, pk=pk, entity_code=mine)[1].status_code == 403
    new_pk, response = _save(client, user, entity_code=other)
    assert response.status_code == 403
    assert not MinistryFollowUp.objects.filter(pk=new_pk).exists()
    assert MinistryFollowUp.objects.get(pk=pk).entity_code == other

    own_pk, response = _save(client, user, entity_code=mine)
    assert response.status_code == 302
    assert client.post(reverse("ministry_followup_delete", args=[own_pk])).status_code == 302
    assert not MinistryFollowUp.objects.filter(pk=own_pk).exists()
    assert MinistryFollowUp.all_objects.get(pk=own_pk).is_deleted


def test_assignee_updates_own_recommendation_only(
    client, people, django_capture_on_commit_callbacks
):
    principal, owner = people["principal"], people["owner"]
    with django_capture_on_commit_callbacks(execute=True):
        pk, _ = _save(client, principal, recs=[_rec(owner), _rec(people["other"], "توصية غيره")])
    mine = MinistryRecommendation.objects.get(assignee=owner)
    theirs = MinistryRecommendation.objects.get(assignee=people["other"])
    notice = InAppNotification.objects.get(user=owner, title="أُسندت إليك توصية وزارية")
    assert has_pending_recommendations(owner)

    client.force_login(owner)
    page = client.get(reverse("ministry_recommendations_mine")).content.decode()
    assert "توصية سرّية النص" in page and "توصية غيره" not in page
    assert "زائر وزاري اختباري" not in page and "موضوع اختباري" not in page
    assert reverse("ministry_recommendations_mine") in page
    for name in ("ministry_followup_detail", "ministry_followup_edit"):
        assert client.get(reverse(name, args=[pk])).status_code == 403
    assert _save(client, owner, pk=pk)[1].status_code == 403
    url = reverse("ministry_recommendation_update", args=[theirs.pk])
    assert client.post(url, {"status": "done"}).status_code == 403

    url = reverse("ministry_recommendation_update", args=[mine.pk])
    with django_capture_on_commit_callbacks(execute=True):
        client.post(url, {"status": "done", "note": "تم", "evidence": _pdf("proof.pdf")})
    mine.refresh_from_db()
    assert mine.status == "done" and mine.closed_by == owner and mine.closed_at
    assert mine.text == "توصية سرّية النص" and mine.assignee == owner
    assert InAppNotification.objects.filter(user=principal, title="نُفّذت توصية وزارية").exists()
    assert not has_pending_recommendations(owner)
    evidence = reverse("ministry_recommendation_evidence", args=[mine.pk])
    assert client.get(evidence).status_code == 200
    client.force_login(people["other"])
    assert client.get(evidence).status_code == 403

    # مديرُ المتابعة يعيد فتحَها
    client.force_login(principal)
    client.post(url, {"status": "open", "back": "detail"})
    mine.refresh_from_db()
    assert mine.status == "open" and mine.closed_at is None and mine.closed_by is None

    events = {row.changes["event"] for row in AuditLog.objects.filter(object_id=str(mine.pk))}
    assert {"assign", "status", "download"} <= events
    secrets = ("زائر وزاري", "سرّية", "proof")
    logged = str(list(AuditLog.objects.values_list("changes", "object_repr")))
    assert not any(word in logged + notice.title + notice.body for word in secrets)


def test_manager_changes_assignee_and_due_date_and_removes_explicitly(
    client, people, django_capture_on_commit_callbacks
):
    principal, owner = people["principal"], people["owner"]
    first, second = _rec(owner), _rec(owner, "ثانية")
    with django_capture_on_commit_callbacks(execute=True):
        pk, _ = _save(client, principal, recs=[first, second])
    moved = (first[0], first[1], people["other"], _day(30))
    with django_capture_on_commit_callbacks(execute=True):
        _save(client, principal, pk=pk, recs=[moved])
    row = MinistryRecommendation.objects.get(pk=first[0])
    assert row.assignee == people["other"] and row.due_date.isoformat() == _day(30)
    assert InAppNotification.objects.filter(user=people["other"]).count() == 1
    # صفٌّ غائبٌ عن النموذج لا يُحذف إلا بزرّ الحذف.
    assert MinistryRecommendation.objects.filter(followup_id=pk).count() == 2
    _save(client, principal, pk=pk, recs=[moved], removed_id=[second[0]])
    assert MinistryRecommendation.objects.filter(followup_id=pk).count() == 1


def test_teacher_without_recommendations_gets_403(client, people):
    client.force_login(people["teacher"])
    assert client.get(reverse("ministry_followups_board")).status_code == 403
    assert client.get(reverse("ministry_followup_new")).status_code == 403
    assert _save(client, people["teacher"])[1].status_code == 403
    assert not has_pending_recommendations(people["teacher"])


def test_overdue_is_computed_and_never_for_done(client, people):
    owner = people["owner"]
    recs = [_rec(owner, "متأخرة اختبار", due=-1), _rec(owner, "اليوم", due=0)]
    recs.append(_rec(owner, "منفذة قديمة", due=-10))
    pk, _ = _save(client, people["principal"], recs=recs)
    MinistryRecommendation.objects.filter(pk=recs[2][0]).update(status="done")
    overdue = {r.text: r.overdue for r in MinistryRecommendation.objects.all()}
    assert overdue == {"متأخرة اختبار": True, "اليوم": False, "منفذة قديمة": False}
    board = client.get(reverse("ministry_followups_board"))
    assert board.context["totals"]["overdue"] == 1 and board.context["totals"]["open"] == 2
    url = reverse("ministry_followups_board")
    for state, count in (("overdue", 1), ("open", 1), ("closed", 0)):
        assert len(client.get(url, {"state": state}).context["rows"]) == count
    assert len(client.get(url, {"entity": "health_safety"}).context["rows"]) == 0


def test_resubmitting_does_not_duplicate(client, people, django_capture_on_commit_callbacks):
    principal, pk = people["principal"], uuid.uuid4()
    recs = [_rec(people["owner"]), ("", "بلا معرّف", people["owner"], _day(3))]
    client.force_login(principal)
    url = reverse("ministry_followup_edit", args=[pk])
    with django_capture_on_commit_callbacks(execute=True):
        for _ in range(2):
            response = client.post(url, _data(recs, attachments=[_pdf()]))
            assert response.status_code == 302
    assert MinistryFollowUp.objects.count() == 1
    assert MinistryRecommendation.objects.count() == 2
    assert MinistryFollowUpAttachment.objects.count() == 1
    assert InAppNotification.objects.filter(user=people["owner"]).count() == 2
    events = [row.changes["event"] for row in AuditLog.objects.filter(object_id=str(pk))]
    assert events == ["create"]


def test_html_is_rejected_and_pdf_accepted(client, people):
    bad = SimpleUploadedFile("page.html", b"<html></html>", content_type="text/html")
    pk, response = _save(client, people["principal"], attachments=[_pdf(), bad])
    assert response.status_code == 200
    assert not MinistryFollowUp.objects.filter(pk=pk).exists()
    assert not MinistryFollowUpAttachment.objects.exists()
    pk, response = _save(client, people["principal"], attachments=[_pdf("اسم شخص.pdf")])
    assert response.status_code == 302
    row = MinistryFollowUpAttachment.objects.get(followup_id=pk)
    assert row.file.name.endswith(".pdf") and "شخص" not in row.file.name
    download = client.get(reverse("ministry_followup_download", args=[pk, row.pk]))
    assert download.status_code == 200


def test_board_query_count_does_not_grow_with_rows(client, people, django_assert_max_num_queries):
    principal = people["principal"]
    _save(client, principal, recs=[_rec(people["owner"])])
    url = reverse("ministry_followups_board")
    client.get(url)
    with CaptureQueriesContext(connection) as before:
        client.get(url)
    # يُقرأ العددُ فورًا: كلُّ طلبٍ لاحقٍ يصفّر سجلَّ الاستعلامات.
    baseline = len(before)
    assert baseline > 0
    for code in ("health_safety", "activities", "e_learning", "student_protection"):
        _save(client, principal, entity_code=code, recs=[_rec(people["owner"])])
    client.get(url)
    with django_assert_max_num_queries(baseline):
        client.get(url)


def test_menu_link_follows_can_open(client, people):
    link = f'href="{reverse("ministry_followups_board")}"'
    for who, shown in (("principal", True), ("teacher", False)):
        client.force_login(people[who])
        page = client.get(reverse("ministry_recommendations_mine")).content.decode()
        assert (link in page) is shown
