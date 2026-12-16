"""[ROADMAP] هجرةُ المزامنة 0002 حارسةٌ: تُحدِّث ما لم يُمسّ وتترك ما عدّله المطوّر."""

import importlib

import pytest

from roadmap.models import RoadmapDecision, RoadmapItem, RoadmapKpi, RoadmapMeta

pytestmark = pytest.mark.django_db

_sync = importlib.import_module("roadmap.migrations.0002_sync_items_with_merged_work")


def _item(code, status, progress, **kw):
    return RoadmapItem.objects.create(
        code=code, lane="x", title=kw.pop("title", "عنوان"), status=status, progress=progress, **kw
    )


def test_updates_untouched_item_and_appends_note():
    _item("U-07", "doing", 50, note="قديمة")
    assert _sync.sync(RoadmapItem) == ["U-07"]
    item = RoadmapItem.objects.get(code="U-07")
    assert (item.status, item.progress) == ("done", 100)
    assert item.note.startswith("قديمة\n") and "#445" in item.note


def test_developer_edit_is_preserved():
    _item("U-07", "doing", 70)
    assert _sync.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="U-07").progress == 70


def test_idempotent_and_noop_when_absent():
    assert _sync.sync(RoadmapItem) == []
    _item("VI-26", "doing", 50)
    _sync.sync(RoadmapItem)
    assert _sync.sync(RoadmapItem) == []


def test_title_swap_only_for_stale_text():
    _item(
        "DBT-06",
        "todo",
        0,
        title="اعتماديات: (أ) axes (#430 يفشل: جدول axes_accessattemptexpiration غير مصنَّف)",
    )
    _sync.sync(RoadmapItem)
    assert "#461" in RoadmapItem.objects.get(code="DBT-06").title


# ── 0003: مزامنة 2026-09-22 + بنودُ العمل المدموج بلا بند ──

_sync3 = importlib.import_module("roadmap.migrations.0003_sync_items_2026_09_22")


def test_0003_closes_untouched_item_with_pr():
    _item("H-02", "doing", 60, note="قديمة")
    assert _sync3.sync(RoadmapItem) == ["H-02"]
    item = RoadmapItem.objects.get(code="H-02")
    assert (item.status, item.progress, item.pr) == ("done", 100, "#423 #450")
    assert item.note.startswith("قديمة\n[2026-09-22]")


def test_0003_note_only_update_keeps_status_and_pr():
    _item("U-02", "doing", 50, pr="")
    _sync3.sync(RoadmapItem)
    item = RoadmapItem.objects.get(code="U-02")
    assert (item.status, item.progress, item.pr) == ("doing", 50, "")
    assert "#408 مدموج" in item.note


def test_0003_developer_edit_is_preserved():
    _item("DBT-19", "doing", 40)
    assert _sync3.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="DBT-19").progress == 40


def test_0003_adds_missing_items_once():
    _item("N-008", "doing", 10, title="أُنشئ يدوياً")
    created = _sync3.add_missing(RoadmapItem)
    assert "N-008" not in created and "N-012" in created
    assert RoadmapItem.objects.get(code="N-008").title == "أُنشئ يدوياً"
    new = RoadmapItem.objects.get(code="N-012")
    assert (new.status, new.progress, new.pr) == ("done", 100, "#481")
    assert _sync3.add_missing(RoadmapItem) == []


def test_0003_does_not_decide_d12():
    """الحسمُ للمالك: لا تحديثَ لـU-30 في الهجرة."""
    assert "U-30" not in {u[0] for u in _sync3.UPDATES}


def test_0003_note_only_update_is_idempotent():
    _item("U-02", "doing", 50)
    assert _sync3.sync(RoadmapItem) == ["U-02"]
    assert _sync3.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="U-02").note.count("#408") == 1


# ── 0004: مزامنة 2026-09-23 + حسمُ D-12 ──

_sync4 = importlib.import_module("roadmap.migrations.0004_sync_items_2026_09_23")


def test_0004_closes_u30_once():
    _item("U-30", "doing", 80)
    assert _sync4.sync(RoadmapItem) == ["U-30"]
    assert _sync4.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="U-30").status == "done"


def test_0004_decides_only_an_open_decision():
    from roadmap.models import RoadmapDecision

    RoadmapDecision.objects.create(code="D-12", title="قرارات المظهر", status="open")
    assert _sync4.decide(RoadmapDecision) == ["D-12"]
    d12 = RoadmapDecision.objects.get(code="D-12")
    assert (d12.status, str(d12.decision_date)) == ("decided", "2026-09-23")
    assert _sync4.decide(RoadmapDecision) == []


def test_0004_adds_n013():
    assert _sync4.add_missing(RoadmapItem) == ["N-013"]
    assert RoadmapItem.objects.get(code="N-013").pr == "#489"


# ── 0005: DBT-22 وN-014 ──

_sync5 = importlib.import_module("roadmap.migrations.0005_sync_items_2026_09_23b")


def test_0005_closes_dbt22_once_and_adds_n014():
    _item("DBT-22", "todo", 0)
    assert _sync5.sync(RoadmapItem) == ["DBT-22"]
    assert _sync5.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="DBT-22").pr == "#492"
    assert _sync5.add_missing(RoadmapItem) == ["N-014"]


# ── 0006: حزمةُ القياس والديونُ المحجوبة ──

_sync6 = importlib.import_module("roadmap.migrations.0006_sync_items_2026_09_23c")


def test_0006_closes_measurement_items_and_starts_the_half_done_ones():
    for code in ("M-00", "Q-03", "Q-01"):
        _item(code, "todo", 0)
    assert _sync6.sync(RoadmapItem) == ["M-00", "Q-03", "Q-01"]
    assert _sync6.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="M-00").status == "done"
    q1 = RoadmapItem.objects.get(code="Q-01")
    assert (q1.status, q1.progress) == ("doing", 60)


def test_0006_blocks_sentry_debts_instead_of_closing_them():
    _item("DBT-14", "todo", 0)
    _sync6.sync(RoadmapItem)
    item = RoadmapItem.objects.get(code="DBT-14")
    assert (item.status, item.pr) == ("blocked", "")
    assert "Sentry" in item.note


def test_0006_developer_edit_is_preserved():
    _item("DBT-13", "doing", 30)
    assert _sync6.sync(RoadmapItem) == []


def test_0006_adds_the_unrecorded_merged_work_once():
    created = _sync6.add_missing(RoadmapItem)
    assert created[0] == "N-015" and created[-1] == "N-021" and len(created) == 7
    assert _sync6.add_missing(RoadmapItem) == []


def test_0006_links_admin_work_to_the_owner_items():
    _sync6.add_missing(RoadmapItem)
    assert "OWN-27" in RoadmapItem.objects.get(code="N-019").note
    assert "OWN-22" in RoadmapItem.objects.get(code="N-021").note


# ── 0007: نظام أنماط التخطيط المركزيّة (LAY-01..07، LK1..5، D-16) ──

_sync7 = importlib.import_module("roadmap.migrations.0007_layout_system_items")


def test_0007_adds_lay_items_once_after_existing_order():
    _item("U-33", "todo", 0, sort_order=500)
    assert _sync7.add_items(RoadmapItem) == [f"LAY-0{n}" for n in range(1, 8)]
    assert _sync7.add_items(RoadmapItem) == []
    first = RoadmapItem.objects.get(code="LAY-01")
    assert (first.status, first.gate, first.sort_order) == ("todo", "owner", 501)
    assert first.date_basis.startswith("مقترَح")
    assert RoadmapItem.objects.get(code="LAY-07").lane == "desktop"


def test_0007_adds_kpis_and_open_decision_once():
    from roadmap.models import RoadmapDecision, RoadmapKpi

    assert _sync7.add_kpis(RoadmapKpi) == ["LK1", "LK2", "LK3", "LK4", "LK5"]
    assert _sync7.add_kpis(RoadmapKpi) == []
    lk3 = RoadmapKpi.objects.get(code="LK3")
    assert (lk3.baseline, lk3.target, lk3.direction) == (24.3, 100, "up")
    assert _sync7.add_decision(RoadmapDecision) == ["D-16"]
    assert _sync7.add_decision(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="D-16").status == "open"


def test_0007_annotates_once_without_touching_dates_or_status():
    from datetime import date

    _item("VI-24", "todo", 0, start_date=date(2026, 11, 2), end_date=date(2026, 12, 17))
    _item("U-33", "doing", 30, note="قديمة")
    assert _sync7.annotate(RoadmapItem) == ["U-33", "VI-24"]
    vi24 = RoadmapItem.objects.get(code="VI-24")
    assert (str(vi24.start_date), str(vi24.end_date)) == ("2026-11-02", "2026-12-17")
    assert "LAY-05" in vi24.note
    u33 = RoadmapItem.objects.get(code="U-33")
    assert (u33.status, u33.progress) == ("doing", 30)
    assert u33.note.startswith("قديمة\n[2026-09-23]")
    assert _sync7.annotate(RoadmapItem) == []


# ── 0008: Q-01/Q-02 وH-01 وحسمُ D-16 ودَينُ حجم CSS ──

_sync8 = importlib.import_module("roadmap.migrations.0008_sync_items_2026_09_24")


def test_0008_closes_the_merged_items_once():
    for code, status, progress in (
        ("Q-01", "doing", 60),
        ("H-01", "todo", 0),
        ("LAY-02", "todo", 0),
    ):
        _item(code, status, progress)
    assert _sync8.sync(RoadmapItem) == ["Q-01", "H-01", "LAY-02"]
    assert _sync8.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="H-01").pr == "#513"
    lay2 = RoadmapItem.objects.get(code="LAY-02")
    assert (lay2.status, lay2.progress, lay2.pr) == ("doing", 60, "")


def test_0008_does_not_close_lay01_before_its_pr_merges():
    assert "LAY-01" not in {u[0] for u in _sync8.UPDATES}


def test_0008_decides_d16_on_the_owners_date():
    from roadmap.models import RoadmapDecision

    RoadmapDecision.objects.create(code="D-16", title="أنماط التخطيط", status="open")
    assert _sync8.decide(RoadmapDecision) == ["D-16"]
    assert str(RoadmapDecision.objects.get(code="D-16").decision_date) == "2026-09-23"
    assert _sync8.decide(RoadmapDecision) == []


def test_0008_adds_the_css_debt_open_and_the_merged_work_closed():
    assert _sync8.add_missing(RoadmapItem) == ["DBT-36", "N-022", "N-023", "N-024", "N-025"]
    debt = RoadmapItem.objects.get(code="DBT-36")
    assert (debt.status, debt.end_date, debt.lane) == ("todo", None, "debt")
    assert RoadmapItem.objects.get(code="N-025").pr == "#512 #516"
    assert _sync8.add_missing(RoadmapItem) == []


# ── 0009: LAY-01/LAY-02 بـ#517، وH-03 جزئيّاً، وM-11 ──

_sync9 = importlib.import_module("roadmap.migrations.0009_sync_items_2026_09_24b")


def test_0009_closes_the_layout_items_and_keeps_h03_open():
    for code, status, progress in (
        ("LAY-01", "todo", 0),
        ("LAY-02", "doing", 60),
        ("H-03", "doing", 30),
    ):
        _item(code, status, progress)
    assert _sync9.sync(RoadmapItem) == ["LAY-01", "LAY-02", "H-03"]
    assert _sync9.sync(RoadmapItem) == []
    h03 = RoadmapItem.objects.get(code="H-03")
    assert (h03.status, h03.progress) == ("doing", 70)
    assert RoadmapItem.objects.get(code="LAY-01").pr == "#517"


def test_0009_adds_the_nightly_fix_once():
    assert _sync9.add_missing(RoadmapItem) == ["N-026", "N-027", "N-028"]
    assert "#422" in RoadmapItem.objects.get(code="N-026").note
    assert _sync9.add_missing(RoadmapItem) == []


# ── 0010: بنودُ المالك من لقطة claude.ai ──

_sync10 = importlib.import_module("roadmap.migrations.0010_owner_items_from_snapshot")


def test_0010_brings_the_23_snapshot_items_once():
    created = _sync10.add_missing(RoadmapItem)
    assert len(created) == 23 and created[0] == "OWN-09" and created[-1] == "DONE-26"
    assert _sync10.add_missing(RoadmapItem) == []


def test_0010_closes_the_items_that_waited_for_477():
    _sync10.add_missing(RoadmapItem)
    for code in ("OWN-26", "OWN-27", "OWN-28"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.pr) == ("done", 100, "#477")


def test_0010_closes_own20_done_since_298():
    _sync10.add_missing(RoadmapItem)
    own20 = RoadmapItem.objects.get(code="OWN-20")
    assert (own20.status, own20.pr) == ("done", "#298")


def test_0010_keeps_an_item_the_developer_added_first():
    _item("OWN-20", "doing", 40, title="أضافه المطوّر")
    _sync10.add_missing(RoadmapItem)
    assert RoadmapItem.objects.get(code="OWN-20").title == "أضافه المطوّر"


def test_0010_publishes_no_personal_number_nor_the_temporary_password_scheme():
    import json
    import re

    blob = json.dumps(_sync10.ITEMS, ensure_ascii=False)
    assert not re.findall(r"\d{5,}", blob)
    assert "AUg" not in blob


# ── 0011: #519 و#508 و#526، وثلاثةُ أعمالٍ بلا بند، وأوّلُ مؤشّراتٍ تُحدَّث في هجرة ──

_sync11 = importlib.import_module("roadmap.migrations.0011_sync_items_2026_09_24c")


def test_0011_moves_the_items_and_leaves_lay03_alone():
    for code in ("VI-28", "H-06", "VI-29", "OWN-19", "OWN-21", "M-07", "DBT-36", "LAY-03"):
        _item(code, "todo", 0)
    assert _sync11.sync(RoadmapItem) == [
        "VI-28",
        "H-06",
        "H-06",
        "VI-29",
        "OWN-19",
        "OWN-21",
        "M-07",
        "DBT-36",
    ]
    assert _sync11.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="VI-28").pr == "#519"
    h06 = RoadmapItem.objects.get(code="H-06")
    assert (h06.status, h06.progress, h06.pr) == ("done", 100, "#519 #529")
    assert "#519:" in h06.note and "#529" in h06.note
    own19 = RoadmapItem.objects.get(code="OWN-19")
    assert (own19.status, own19.progress, own19.pr) == ("doing", 90, "#526")
    vi29 = RoadmapItem.objects.get(code="VI-29")
    assert (vi29.status, vi29.pr) == ("todo", "") and "card-flow" in vi29.note
    lay03 = RoadmapItem.objects.get(code="LAY-03")
    assert (lay03.status, lay03.note) == ("todo", "")


def test_0011_adds_the_merged_work_once():
    assert _sync11.add_missing(RoadmapItem) == ["N-029", "N-030", "N-031"]
    assert RoadmapItem.objects.get(code="N-031").pr == "#514"
    assert _sync11.add_missing(RoadmapItem) == []


def _kpi(code, current, measured_at, **kw):
    return RoadmapKpi.objects.create(
        code=code,
        lane="frontend",
        name="مؤشّر",
        baseline=current,
        current=current,
        measured_at=measured_at,
        **kw,
    )


def test_0011_updates_an_untouched_kpi_and_keeps_both_points():
    _kpi("LK5", 1088.0, _sync11.KPI_MEASURED, source="scripts/x")
    assert _sync11.sync_kpis(RoadmapKpi) == ["LK5"]
    kpi = RoadmapKpi.objects.get(code="LK5")
    assert (kpi.current, kpi.baseline, kpi.measured_at) == (998.0, 1088.0, _sync11.DAY)
    assert kpi.history == [{"d": "2026-09-23", "v": 1088.0}, {"d": "2026-09-24", "v": 998.0}]
    assert "917a5bab" in kpi.source
    assert _sync11.sync_kpis(RoadmapKpi) == []


def test_0011_leaves_a_kpi_the_developer_remeasured():
    _kpi("LK2", 12.0, _sync11.DAY)
    assert _sync11.sync_kpis(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="LK2").current == 12.0


def test_0011_records_lk2_back_at_nine_after_529():
    _kpi("LK2", 9.0, _sync11.KPI_MEASURED)
    assert _sync11.sync_kpis(RoadmapKpi) == ["LK2"]
    kpi = RoadmapKpi.objects.get(code="LK2")
    assert (kpi.current, kpi.measured_at) == (9.0, _sync11.DAY)
    assert "410aa186" in kpi.source


# ── 0012: خطّةُ إصلاح توليد الجدول (SCH-01..16، OWN-31، D-17، SK1..5) ──

_sync12 = importlib.import_module("roadmap.migrations.0012_schedule_generation_plan")


def test_0012_adds_the_plan_items_and_the_owner_item_once():
    created = _sync12.add_items(RoadmapItem)
    assert created == [f"SCH-{n:02d}" for n in range(1, 17)] + ["OWN-31"]
    assert _sync12.add_items(RoadmapItem) == []
    first = RoadmapItem.objects.get(code="SCH-01")
    assert (first.status, first.progress, first.pr, first.src) == ("doing", 60, "", "SCH")
    gate = RoadmapItem.objects.get(code="SCH-05")
    assert gate.gate == "owner" and "D-17" in gate.deps
    assert "#531" in RoadmapItem.objects.get(code="SCH-08").deps
    assert RoadmapItem.objects.get(code="OWN-31").gate == "owner"


def test_0012_keeps_an_item_the_developer_added_first():
    _item("SCH-01", "done", 100, title="أُنشئ يدوياً")
    assert "SCH-01" not in _sync12.add_items(RoadmapItem)
    assert RoadmapItem.objects.get(code="SCH-01").title == "أُنشئ يدوياً"


def test_0012_opens_d17_without_deciding_it():
    from roadmap.models import RoadmapDecision

    assert _sync12.add_decision(RoadmapDecision) == ["D-17"]
    assert _sync12.add_decision(RoadmapDecision) == []
    d17 = RoadmapDecision.objects.get(code="D-17")
    assert (d17.status, d17.decision_date, d17.blocks) == ("open", None, "SCH-05")


def test_0012_adds_the_kpis_with_their_first_measurement():
    assert _sync12.add_kpis(RoadmapKpi) == ["SK1", "SK2", "SK3", "SK4", "SK5"]
    assert _sync12.add_kpis(RoadmapKpi) == []
    sk1 = RoadmapKpi.objects.get(code="SK1")
    assert (sk1.current, sk1.target, sk1.direction) == (12.0, 0.0, "down")
    assert sk1.history == [{"d": "2026-09-24", "v": 12.0}]


# ── 0013: حسمُ D-17 وأثرُه، وOWN-19/OWN-22، وN-032 ──

_sync13 = importlib.import_module("roadmap.migrations.0013_sync_items_2026_09_24d")


def test_0013_decides_d17_once_and_records_the_owner_ruling():
    from roadmap.models import RoadmapDecision

    RoadmapDecision.objects.create(
        code="D-17", title="HC6", status="open", recommendation="(أ) تبقى."
    )
    assert _sync13.decide(RoadmapDecision) == ["D-17"]
    assert _sync13.decide(RoadmapDecision) == []
    d17 = RoadmapDecision.objects.get(code="D-17")
    assert (d17.status, str(d17.decision_date)) == ("decided", "2026-09-24")
    assert (
        d17.recommendation.startswith("(أ) تبقى.\n") and _sync13.OWNER_RULING in d17.recommendation
    )


def test_0013_leaves_a_decision_the_owner_already_took():
    from roadmap.models import RoadmapDecision

    RoadmapDecision.objects.create(code="D-17", title="HC6", status="decided")
    assert _sync13.decide(RoadmapDecision) == []


def test_0013_closes_the_admin_items_and_unblocks_sch05():
    _item("OWN-19", "doing", 90, pr="#526")
    _item("OWN-22", "todo", 0)
    _item("SCH-03", "doing", 5)
    _item("SCH-05", "doing", 0, gate="owner")
    _item("Q-12", "todo", 0)
    _item("Q-08", "todo", 0)
    assert _sync13.sync(RoadmapItem) == ["OWN-19", "OWN-22", "SCH-03", "SCH-05", "Q-12", "Q-08"]
    assert _sync13.sync(RoadmapItem) == []
    own19 = RoadmapItem.objects.get(code="OWN-19")
    assert (own19.status, own19.pr) == ("done", "#526 #533")
    sch05 = RoadmapItem.objects.get(code="SCH-05")
    assert (sch05.status, sch05.gate) == ("doing", "") and "D-17" in sch05.note
    sch03 = RoadmapItem.objects.get(code="SCH-03")
    assert (sch03.status, sch03.progress, sch03.gate) == ("doing", 5, "")
    q08 = RoadmapItem.objects.get(code="Q-08")
    assert (q08.status, q08.progress, q08.pr) == ("doing", 60, "#537")


def test_0013_adds_n032_closed_and_sch17_open():
    assert _sync13.add_missing(RoadmapItem) == ["N-032", "SCH-17", "SCH-18"]
    assert _sync13.add_missing(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-032").pr == "#531"
    sch17 = RoadmapItem.objects.get(code="SCH-17")
    assert (sch17.status, sch17.pr, str(sch17.end_date), sch17.src) == (
        "todo",
        "",
        "2026-09-26",
        "SCH",
    )
    assert (sch17.effort, sch17.deps) == (0.5, "D-17") and "break_at=never" in sch17.criterion


def test_0013_annotates_md9_only_when_already_decided():
    from roadmap.models import RoadmapDecision

    RoadmapDecision.objects.create(
        code="MD9", title="PWA", status="decided", recommendation="(ب) standalone."
    )
    assert _sync13.annotate_decisions(RoadmapDecision) == ["MD9"]
    assert _sync13.annotate_decisions(RoadmapDecision) == []
    assert "#537" in RoadmapDecision.objects.get(code="MD9").recommendation
    RoadmapDecision.objects.filter(code="MD9").update(status="open", recommendation="")
    assert _sync13.annotate_decisions(RoadmapDecision) == []


def test_0013_records_d18_decided_once_and_its_item():
    from roadmap.models import RoadmapDecision

    assert _sync13.add_decisions(RoadmapDecision) == ["D-18"]
    assert _sync13.add_decisions(RoadmapDecision) == []
    d18 = RoadmapDecision.objects.get(code="D-18")
    assert (d18.status, str(d18.decision_date)) == ("decided", "2026-09-24")
    assert _sync13.ADJACENCY_RULING in d18.recommendation
    _sync13.add_missing(RoadmapItem)
    sch18 = RoadmapItem.objects.get(code="SCH-18")
    assert (sch18.status, sch18.deps, sch18.sort_order) == ("todo", "D-18", 618)


def test_0013_leaves_a_d18_the_developer_wrote_first():
    from roadmap.models import RoadmapDecision

    RoadmapDecision.objects.create(code="D-18", title="كتبه المطوّر", status="open")
    assert _sync13.add_decisions(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="D-18").title == "كتبه المطوّر"


# ── 0014: ما دُمج بعد 0011، وقياساتُ المؤشّرات على main@be8be7cc ──

_sync14 = importlib.import_module("roadmap.migrations.0014_sync_items_2026_09_24e")


def test_0014_moves_the_merged_items_once():
    starts = {
        "LAY-03": ("todo", 0),
        "M-01": ("todo", 0),
        "H-04": ("todo", 0),
        "H-05": ("todo", 0),
        "M-03": ("todo", 0),
        "M-04": ("todo", 0),
        "OWN-24": ("todo", 0),
        "OWN-21": ("doing", 50),
        "OWN-19": ("done", 100),
        "DBT-36": ("todo", 0),
    }
    for code, (status, progress) in starts.items():
        _item(code, status, progress)
    assert _sync14.sync(RoadmapItem) == list(starts)
    assert _sync14.sync(RoadmapItem) == []
    got = {c: RoadmapItem.objects.get(code=c) for c in starts}
    assert (got["LAY-03"].status, got["LAY-03"].progress, got["LAY-03"].pr) == (
        "doing",
        50,
        "#532 #539 #543",
    )
    assert (got["LAY-03"].start_date, got["LAY-03"].gate) == (None, "")
    for code in ("M-01", "H-04", "H-05", "M-03", "OWN-24"):
        assert (got[code].status, got[code].progress) == ("done", 100), code
    assert got["H-05"].pr == got["H-04"].pr == got["M-03"].pr == "#549"
    assert (got["M-04"].status, got["M-04"].progress) == ("doing", 40)
    assert (got["OWN-21"].progress, got["OWN-21"].pr) == (60, "#508 #541")
    assert got["OWN-19"].pr == "#526 #533 #541" and "filter_horizontal" in got["OWN-19"].note
    assert "470KB" in got["DBT-36"].note


def test_0014_leaves_an_item_the_developer_moved():
    _item("M-04", "doing", 70)
    _item("OWN-21", "doing", 75)
    assert _sync14.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="M-04").progress == 70


def test_0014_adds_n033_closed_once():
    assert _sync14.add_missing(RoadmapItem) == ["N-033"]
    assert _sync14.add_missing(RoadmapItem) == []
    n033 = RoadmapItem.objects.get(code="N-033")
    assert (n033.status, n033.pr, n033.src) == ("done", "#546", "NEW")
    assert "D-19" in n033.note


def test_0014_replaces_todays_point_instead_of_adding_a_second_one():
    RoadmapKpi.objects.create(
        code="LK2",
        lane="frontend",
        name="حدود",
        baseline=9.0,
        current=9.0,
        measured_at=_sync14.DAY,
        history=[{"d": "2026-09-23", "v": 9.0}, {"d": "2026-09-24", "v": 9.0}],
    )
    RoadmapKpi.objects.create(
        code="LK1",
        lane="frontend",
        name="أنماط",
        baseline=0.0,
        current=0.0,
        measured_at=_sync14.DAY,
    )
    assert _sync14.sync_kpis(RoadmapKpi) == ["LK1", "LK2"]
    assert _sync14.sync_kpis(RoadmapKpi) == []
    lk2 = RoadmapKpi.objects.get(code="LK2")
    assert (lk2.current, lk2.baseline) == (5.0, 9.0)
    assert lk2.history == [{"d": "2026-09-23", "v": 9.0}, {"d": "2026-09-24", "v": 5.0}]
    assert "be8be7cc" in lk2.source


def test_0014_leaves_a_kpi_the_developer_remeasured():
    RoadmapKpi.objects.create(
        code="LK5",
        lane="frontend",
        name="أسطر",
        baseline=1088.0,
        current=970.0,
        measured_at=_sync14.DAY,
    )
    assert _sync14.sync_kpis(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="LK5").current == 970.0


def test_0014_fills_the_text_mode_mobile_kpis_only_when_never_measured():
    for code in ("MK1", "MK2", "MK7", "MK18"):
        RoadmapKpi.objects.create(
            code=code, lane="mobile", name=code, text_mode=True, baseline_text="نصّ"
        )
    RoadmapKpi.objects.filter(code="MK2").update(current=3.0, measured_at=_sync14.DAY)
    assert _sync14.first_readings(RoadmapKpi) == ["MK1", "MK7", "MK18"]
    assert _sync14.first_readings(RoadmapKpi) == []
    mk1 = RoadmapKpi.objects.get(code="MK1")
    assert (mk1.current, mk1.unit, mk1.history) == (0.2, "pct", [{"d": "2026-09-24", "v": 0.2}])
    assert RoadmapKpi.objects.get(code="MK2").current == 3.0


def test_0014_opens_the_three_verified_debts_undated_and_without_a_pr():
    assert _sync14.add_open_debts(RoadmapItem) == ["DBT-37", "DBT-38", "DBT-39"]
    assert _sync14.add_open_debts(RoadmapItem) == []
    privacy = RoadmapItem.objects.get(code="DBT-37")
    assert (privacy.status, privacy.pr, privacy.start_date, privacy.lane) == (
        "todo",
        "",
        None,
        "sec",
    )
    assert "clean_photo" in privacy.criterion and "PDPPL" in privacy.title
    assert RoadmapItem.objects.get(code="DBT-39").sort_order == 468


def test_0014_leaves_a_debt_the_developer_wrote_first():
    _item("DBT-37", "doing", 30, title="كتبه المطوّر")
    assert _sync14.add_open_debts(RoadmapItem) == ["DBT-38", "DBT-39"]
    assert RoadmapItem.objects.get(code="DBT-37").title == "كتبه المطوّر"


def test_0014_records_d19_decided_once_and_leaves_a_developer_d19():
    from roadmap.models import RoadmapDecision

    assert _sync14.add_decisions(RoadmapDecision) == ["D-19"]
    assert _sync14.add_decisions(RoadmapDecision) == []
    d19 = RoadmapDecision.objects.get(code="D-19")
    assert (d19.status, str(d19.decision_date), d19.blocks) == ("decided", "2026-09-24", "N-033")
    RoadmapDecision.objects.filter(code="D-19").delete()
    RoadmapDecision.objects.create(code="D-19", title="كتبه المطوّر", status="open")
    assert _sync14.add_decisions(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="D-19").title == "كتبه المطوّر"


# ── 0015: خطّةُ الجدول بعد #548، وما دُمج بعد 0014 ──

_sync15 = importlib.import_module("roadmap.migrations.0015_sync_items_2026_09_24f")


def test_0015_closes_the_finished_plan_items_defers_sch06_and_keeps_sch08_open():
    starts = {
        "SCH-01": ("doing", 60),
        "SCH-02": ("doing", 10),
        "SCH-03": ("doing", 5),
        "SCH-04": ("doing", 0),
        "SCH-05": ("doing", 0),
        "SCH-06": ("todo", 0),
        "SCH-07": ("todo", 0),
        "SCH-08": ("todo", 0),
        "SCH-17": ("todo", 0),
        "SCH-18": ("todo", 0),
    }
    for code, (status, progress) in starts.items():
        _item(code, status, progress)
    assert _sync15.sync(RoadmapItem) == list(starts)
    assert _sync15.sync(RoadmapItem) == []
    got = {c: RoadmapItem.objects.get(code=c) for c in starts}
    for code in ("SCH-01", "SCH-02", "SCH-03", "SCH-04", "SCH-05", "SCH-07", "SCH-17", "SCH-18"):
        assert (got[code].status, got[code].progress, got[code].pr) == ("done", 100, "#548"), code
    assert (got["SCH-06"].status, got["SCH-06"].progress) == ("deferred", 80)
    assert "D-20" in got["SCH-06"].note and "D-17" in got["SCH-06"].note
    assert (got["SCH-08"].status, got["SCH-08"].progress) == ("doing", 90)
    assert "لا يُغلق" in got["SCH-08"].note


def test_0015_leaves_a_plan_item_the_owner_session_moved():
    _item("SCH-06", "doing", 95)
    _item("SCH-08", "done", 100)
    assert _sync15.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="SCH-06").progress == 95


def test_0015_closes_own21_and_stacks_two_notes_on_own19():
    _item("OWN-21", "doing", 60, pr="#508 #541")
    _item("OWN-19", "done", 100, pr="#526 #533 #541")
    assert _sync15.sync(RoadmapItem) == ["OWN-21", "OWN-19", "OWN-19"]
    assert _sync15.sync(RoadmapItem) == []
    own21 = RoadmapItem.objects.get(code="OWN-21")
    assert (own21.status, own21.progress, own21.pr) == ("done", 100, "#508 #541 #551")
    assert "ستّ صفحات" in own21.note
    own19 = RoadmapItem.objects.get(code="OWN-19")
    assert own19.pr == "#526 #533 #541 #545 #552"
    assert "permission_names" in own19.note and "كلمة المرور" in own19.note


def test_0015_adds_n034_closed_once():
    assert _sync15.add_missing(RoadmapItem) == ["N-034"]
    assert _sync15.add_missing(RoadmapItem) == []
    n034 = RoadmapItem.objects.get(code="N-034")
    assert (n034.status, n034.pr, n034.sort_order) == ("done", "#548", 469)


def test_0015_records_d20_decided_once_and_leaves_a_developer_d20():
    from roadmap.models import RoadmapDecision

    assert _sync15.add_decisions(RoadmapDecision) == ["D-20"]
    assert _sync15.add_decisions(RoadmapDecision) == []
    d20 = RoadmapDecision.objects.get(code="D-20")
    assert (d20.status, str(d20.decision_date), d20.blocks) == (
        "decided",
        "2026-09-24",
        "SCH-06، SCH-08",
    )
    RoadmapDecision.objects.filter(code="D-20").delete()
    RoadmapDecision.objects.create(code="D-20", title="كتبه المطوّر", status="open")
    assert _sync15.add_decisions(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="D-20").title == "كتبه المطوّر"


def test_0015_closes_dbt05_by_an_operation_not_a_pr():
    _item("DBT-05", "todo", 0)
    assert _sync15.sync(RoadmapItem) == ["DBT-05"]
    assert _sync15.sync(RoadmapItem) == []
    dbt05 = RoadmapItem.objects.get(code="DBT-05")
    assert (dbt05.status, dbt05.progress, dbt05.pr) == ("done", 100, "")
    assert "archive/wave3-f-2026-09-24" in dbt05.note


# ── 0016: اعتمادُ الجدول الجديد وقياسُه، و#555 و#563، وأربعةَ عشرَ ديناً ──

_sync16 = importlib.import_module("roadmap.migrations.0016_sync_items_2026_09_24g")


def test_0016_adds_notes_and_closes_dbt39_and_dbt37():
    starts = {
        "SCH-08": ("doing", 90),
        "DBT-39": ("todo", 0),
        "DBT-37": ("todo", 0),
        "OWN-09": ("done", 100),
        "OWN-22": ("done", 100),
        "SCH-11": ("todo", 0),
        "DBT-36": ("todo", 0),
        "Q-11": ("todo", 0),
        "VI-13": ("todo", 0),
    }
    for code, (status, progress) in starts.items():
        _item(code, status, progress)
    assert _sync16.sync(RoadmapItem) == list(starts)
    assert _sync16.sync(RoadmapItem) == []
    for code, (status, progress) in starts.items():
        item = RoadmapItem.objects.get(code=code)
        want = ("done", 100) if code in ("DBT-39", "DBT-37") else (status, progress)
        assert (item.status, item.progress) == want, code
    assert RoadmapItem.objects.get(code="DBT-39").pr == "#559"
    assert RoadmapItem.objects.get(code="DBT-37").pr == "#560"
    assert "c2dba53a" in RoadmapItem.objects.get(code="SCH-08").note
    assert "22.8%" in RoadmapItem.objects.get(code="SCH-11").note


def test_0016_adds_vi34_n036_n037_n038_closed_once():
    assert _sync16.add_missing(RoadmapItem) == ["VI-34", "N-036", "N-037", "N-038"]
    assert _sync16.add_missing(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-036").pr == "#563"
    assert RoadmapItem.objects.get(code="N-037").pr == "#547"
    n038 = RoadmapItem.objects.get(code="N-038")
    assert (n038.status, n038.pr, n038.lane) == ("done", "#562", "desktop")
    assert "لا يُوسَم منجزاً بصريّاً" in n038.note
    vi34 = RoadmapItem.objects.get(code="VI-34")
    assert (vi34.status, vi34.pr, vi34.lane, vi34.src) == ("done", "#555", "frontend", "VI")
    assert "js_icon_problems" in vi34.note


def test_0016_registers_the_fourteen_debts_two_closed_as_no_debt_and_one_by_565():
    assert _sync16.add_open_debts(RoadmapItem) == [f"DBT-{n}" for n in range(40, 54)]
    assert _sync16.add_open_debts(RoadmapItem) == []
    assert not RoadmapItem.objects.filter(code="DBT-37").exists()
    closed = {"DBT-40", "DBT-42", "DBT-41"}
    for i in RoadmapItem.objects.filter(code__in=[f"DBT-{n}" for n in range(40, 54)]):
        want = ("done", 100) if i.code in closed else ("todo", 0)
        pr = "#565" if i.code == "DBT-41" else ""
        assert (i.status, i.progress, i.pr, i.src) == (*want, pr, "DBT"), i.code
    assert RoadmapItem.objects.get(code="DBT-40").start_date == _sync16.DAY
    assert RoadmapItem.objects.get(code="DBT-44").start_date is None
    assert "DOCUMENTS_ONLY" in RoadmapItem.objects.get(code="DBT-40").note
    assert "أُغلق بـ#565" in RoadmapItem.objects.get(code="DBT-41").note
    assert "KNOWN_UNCLEANED" in RoadmapItem.objects.get(code="DBT-43").note


def test_0016_keeps_a_debt_the_developer_wrote_first():
    _item("DBT-44", "doing", 20, title="كتبه المطوّر")
    assert "DBT-44" not in _sync16.add_open_debts(RoadmapItem)
    assert RoadmapItem.objects.get(code="DBT-44").title == "كتبه المطوّر"


def test_0016_records_the_production_measurement_and_keeps_the_baseline():
    values = {"SK1": 12.0, "SK2": 98.2, "SK3": 17.9, "SK4": 26.0, "SK5": 0.0}
    for code, value in values.items():
        RoadmapKpi.objects.create(
            code=code,
            lane="backend",
            name=code,
            baseline=value,
            current=value,
            measured_at=_sync16.DAY,
            history=[{"d": "2026-09-24", "v": value}],
        )
    assert _sync16.sync_kpis(RoadmapKpi) == ["SK1", "SK2", "SK3", "SK4", "SK5"]
    assert _sync16.sync_kpis(RoadmapKpi) == []
    sk1 = RoadmapKpi.objects.get(code="SK1")
    assert (sk1.baseline, sk1.current) == (12.0, 7.0)
    assert sk1.history == [{"d": "2026-09-24", "v": 7.0}]
    assert RoadmapKpi.objects.get(code="SK3").current == 6.1
    assert RoadmapKpi.objects.get(code="SK5").current == 2.0


def test_0016_leaves_a_kpi_the_developer_remeasured():
    RoadmapKpi.objects.create(
        code="SK1", lane="backend", name="SK1", baseline=12.0, current=5.0, measured_at=_sync16.DAY
    )
    assert _sync16.sync_kpis(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="SK1").current == 5.0


# ── 0017: خطّةُ إصلاح الهويّة (VI-35..53، VD1..8، V-K26..39، PK29) ──

_sync17 = importlib.import_module("roadmap.migrations.0017_identity_remediation_plan")


def test_0017_adds_the_nineteen_items_once_with_owner_gates_and_2027_dates():
    created = _sync17.add_items(RoadmapItem)
    assert created == [f"VI-{n}" for n in range(35, 54)]
    assert _sync17.add_items(RoadmapItem) == []
    vi36 = RoadmapItem.objects.get(code="VI-36")
    assert (vi36.status, vi36.gate, vi36.src) == ("todo", "owner", "VI")
    assert vi36.date_basis.startswith("مقترَح") and "VD1" in vi36.deps
    assert str(RoadmapItem.objects.get(code="VI-48").end_date) == "2027-01-28"
    assert RoadmapItem.objects.get(code="VI-49").lane == "quality"
    assert RoadmapItem.objects.get(code="VI-53").lane == "product"
    assert not RoadmapItem.objects.filter(code="VI-34").exists()


def test_0017_keeps_an_item_the_developer_wrote_first():
    _item("VI-40", "doing", 30, title="كتبه المطوّر")
    assert "VI-40" not in _sync17.add_items(RoadmapItem)
    assert RoadmapItem.objects.get(code="VI-40").title == "كتبه المطوّر"


def test_0017_opens_the_eight_decisions_without_deciding_any():
    from roadmap.models import RoadmapDecision

    assert _sync17.add_decisions(RoadmapDecision) == [f"VD{n}" for n in range(1, 9)]
    assert _sync17.add_decisions(RoadmapDecision) == []
    decisions = list(RoadmapDecision.objects.filter(code__startswith="VD"))
    assert all(
        (d.status, d.decision_date, d.decider) == ("open", None, "المالك") for d in decisions
    )
    assert RoadmapDecision.objects.get(code="VD1").blocks == "VI-36"
    assert RoadmapDecision.objects.get(code="VD2").due == "2026-11-05"


def test_0017_renumbers_the_kpis_and_records_the_two_measured_today():
    assert _sync17.add_kpis(RoadmapKpi) == [
        "V-K26", "V-K27", "V-K28", "V-K29", "V-K30", "V-K31", "V-K32", "V-K33", "V-K34", "V-K35",
        "V-K36", "V-K37", "V-K38", "V-K39", "PK29",
    ]  # fmt: skip
    assert _sync17.add_kpis(RoadmapKpi) == []
    k26 = RoadmapKpi.objects.get(code="V-K26")
    assert (k26.baseline, k26.current, k26.extra["plan_code"]) == (3.0, 0.0, "V-K24")
    assert k26.history == [{"d": "2026-09-24", "v": 0.0}]
    assert RoadmapKpi.objects.get(code="V-K28").measured_at is None
    assert RoadmapKpi.objects.get(code="V-K33").text_mode is True
    assert RoadmapKpi.objects.get(code="V-K39").extra["plan_code"] == "V-K38"
    pk29 = RoadmapKpi.objects.get(code="PK29")
    assert (pk29.baseline, pk29.target, pk29.extra["plan_code"]) == (7.1, 8.2, "PK1b")


def test_0017_does_not_create_the_kpi_that_already_exists_as_vk25():
    RoadmapKpi.objects.create(
        code="V-K25", lane="quality", name="لقطات", baseline=0.0, current=0.0, target=5.0
    )
    RoadmapKpi.objects.create(code="V-K26", lane="frontend", name="كتبه المطوّر", current=9.0)
    assert "V-K26" not in _sync17.add_kpis(RoadmapKpi)
    assert RoadmapKpi.objects.get(code="V-K26").name == "كتبه المطوّر"
    assert _sync17.sync_kpi_notes(RoadmapKpi) == ["V-K25"]
    assert _sync17.sync_kpi_notes(RoadmapKpi) == []
    assert "12 صفحةً" in RoadmapKpi.objects.get(code="V-K25").source


def test_0017_adds_notes_only_without_touching_status_or_dates():
    from datetime import date

    _item("LAY-05", "todo", 0, start_date=date(2026, 11, 16), end_date=date(2026, 11, 30))
    _item("VI-13", "todo", 0)
    _item("VI-25", "doing", 30)
    assert _sync17.sync_notes(RoadmapItem) == ["VI-13", "LAY-05"]
    assert _sync17.sync_notes(RoadmapItem) == []
    lay05 = RoadmapItem.objects.get(code="LAY-05")
    assert (lay05.status, str(lay05.start_date), str(lay05.end_date)) == (
        "todo",
        "2026-11-16",
        "2026-11-30",
    )
    assert "لم يُغيَّر موعدُه" in lay05.note
    assert RoadmapItem.objects.get(code="VI-25").note == ""


def test_0017_notes_that_562_already_did_part_of_vi36():
    _item("VI-36", "todo", 0)
    assert _sync17.sync_notes(RoadmapItem) == ["VI-36"]
    vi36 = RoadmapItem.objects.get(code="VI-36")
    assert (vi36.status, vi36.progress) == ("todo", 0)
    assert "#562" in vi36.note and "VD1" in vi36.note


# ── 0018: ما دُمج بعد دفع 0016 (#564 #566 #568 #569 #570 #553 #556 #573 #575 #576) ──

_sync18 = importlib.import_module("roadmap.migrations.0018_sync_items_2026_09_25")


def _seed18():
    """البنودُ كما تتركها 0016 و0017 على الإنتاج: حالتُها وطلباتُها."""
    for code, status, progress, pr in (
        ("SCH-14", "todo", 0, ""),
        ("SCH-15", "todo", 0, ""),
        ("SCH-11", "todo", 0, ""),
        ("DBT-43", "todo", 0, ""),
        ("DBT-44", "todo", 0, ""),
        ("DBT-50", "todo", 0, ""),
        ("DBT-51", "todo", 0, ""),
        ("DBT-36", "todo", 0, ""),
        ("VI-34", "done", 100, "#555"),
        ("N-033", "done", 100, "#546"),
        ("OWN-21", "done", 100, "#508 #541 #551"),
        ("OWN-19", "done", 100, "#526 #533 #541 #545 #552"),
    ):
        _item(code, status, progress, pr=pr)


def test_0018_closes_the_merged_plan_items_and_keeps_sch11_in_progress():
    _seed18()
    assert _sync18.sync(RoadmapItem) == [
        "SCH-14",
        "SCH-15",
        "SCH-11",
        "DBT-43",
        "DBT-44",
        "DBT-50",
        "DBT-51",
        "VI-34",
        "N-033",
        "OWN-21",
        "OWN-19",
        "OWN-19",
        "DBT-36",
    ]
    assert _sync18.sync(RoadmapItem) == []
    for code, pr in (
        ("SCH-14", "#564"),
        ("SCH-15", "#564"),
        ("DBT-43", "#575"),
        ("DBT-44", "#576"),
        ("DBT-50", "#566"),
        ("DBT-51", "#566"),
    ):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.pr) == ("done", 100, pr), code
    sch11 = RoadmapItem.objects.get(code="SCH-11")
    assert (sch11.status, sch11.progress, sch11.pr) == ("doing", 15, "#564")
    # نسبةُ 15% تقديرُ جلسة الجدولة لا قياس، والهدفُ لم يُبلَغ، والقياسُ ببذرةٍ واحدة.
    assert "تقديرُ جلسة الجدولة" in sch11.note and "لم يبلغه الوزنُ وحده" in sch11.note
    assert "ببذرةٍ واحدة" in sch11.note and "21.1%" in sch11.note
    assert "13 من 869" in RoadmapItem.objects.get(code="SCH-14").note
    assert "KNOWN_UNCLEANED" in RoadmapItem.objects.get(code="DBT-43").note


def test_0018_appends_pr_tokens_to_the_existing_field_not_over_it():
    _seed18()
    _sync18.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="VI-34").pr == "#555 #566"
    assert RoadmapItem.objects.get(code="N-033").pr == "#546 #568"
    assert RoadmapItem.objects.get(code="OWN-21").pr == "#508 #541 #551 #570"
    # OWN-19 يتلقّى ملاحظتين متتاليتين فتتراكم رموزُ طلباتهما بلا تكرار.
    assert RoadmapItem.objects.get(code="OWN-19").pr == "#526 #533 #541 #545 #552 #553 #556"
    assert _sync18._add_pr("#1 #2", "#2 #3") == "#1 #2 #3"


def test_0018_keeps_dbt36_open_and_states_only_the_measured_margin():
    _seed18()
    _sync18.sync(RoadmapItem)
    dbt36 = RoadmapItem.objects.get(code="DBT-36")
    assert (dbt36.status, dbt36.progress, dbt36.pr) == ("todo", 0, "")
    assert "468.85KB" in dbt36.note and "1.15KB" in dbt36.note


def test_0018_leaves_an_item_the_developer_moved():
    _item("SCH-14", "doing", 40)
    assert "SCH-14" not in _sync18.sync(RoadmapItem)
    assert (
        RoadmapItem.objects.get(code="SCH-14").status,
        RoadmapItem.objects.get(code="SCH-14").progress,
    ) == (
        "doing",
        40,
    )


def test_0018_does_not_touch_the_items_that_wait_for_their_own_pr():
    # DBT-53 ينتظر #572، وSCH-08 ينتظر تحقّقَ الأحد — فلا يُلمسان هنا.
    _item("DBT-53", "todo", 0)
    _item("SCH-08", "doing", 90)
    assert _sync18.sync(RoadmapItem) == []
    assert _sync18.add_debts(RoadmapItem) == ["DBT-54", "DBT-55"]
    assert (
        RoadmapItem.objects.get(code="DBT-53").status,
        RoadmapItem.objects.get(code="SCH-08").progress,
    ) == (
        "todo",
        90,
    )


def test_0018_adds_n039_and_n040_closed_once_and_keeps_a_developer_item():
    assert _sync18.add_missing(RoadmapItem) == ["N-039", "N-040"]
    assert _sync18.add_missing(RoadmapItem) == []
    n039 = RoadmapItem.objects.get(code="N-039")
    assert (n039.status, n039.progress, n039.pr, n039.lane, n039.src) == (
        "done",
        100,
        "#568",
        "backend",
        "NEW",
    )
    # القياسُ بالاختبارات لا بفحصٍ إنتاجيّ، وما بقي مفتوحاً مذكور.
    assert "لا بفحصٍ إنتاجيّ حيّ" in n039.note and "expire_overdue" in n039.note
    n040 = RoadmapItem.objects.get(code="N-040")
    assert (n040.status, n040.pr, n040.lane) == ("done", "#569", "sec")
    assert "لم يُفحص" in n040.note
    RoadmapItem.objects.all().delete()
    _item("N-039", "doing", 30, title="كتبه المطوّر")
    assert "N-039" not in _sync18.add_missing(RoadmapItem)
    assert RoadmapItem.objects.get(code="N-039").title == "كتبه المطوّر"


def test_0018_registers_dbt54_closed_by_573_and_dbt55_open_behind_the_owner_gate():
    assert _sync18.add_debts(RoadmapItem) == ["DBT-54", "DBT-55"]
    assert _sync18.add_debts(RoadmapItem) == []
    dbt54 = RoadmapItem.objects.get(code="DBT-54")
    assert (dbt54.status, dbt54.progress, dbt54.pr, dbt54.src) == ("done", 100, "#573", "DBT")
    assert dbt54.start_date == _sync18.DAY and "ast.dump" in dbt54.note
    dbt55 = RoadmapItem.objects.get(code="DBT-55")
    assert (dbt55.status, dbt55.progress, dbt55.pr, dbt55.gate) == ("todo", 0, "", "owner")
    assert dbt55.start_date is None and dbt55.date_basis == "غير مجدول"
    # الرقمُ 2px تقديرٌ لا قياس، والفارقُ الثامنُ غيرُ محسوم — يُقالان صراحةً.
    assert "تقديرٌ لا قياس" in dbt55.note and "غيرُ محسوم" in dbt55.note
    assert (
        RoadmapItem.objects.get(code="DBT-54").sort_order
        < RoadmapItem.objects.get(code="DBT-55").sort_order
    )


def test_0018_keeps_a_debt_the_developer_wrote_first():
    _item("DBT-55", "doing", 20, title="كتبه المطوّر")
    assert "DBT-55" not in _sync18.add_debts(RoadmapItem)
    assert RoadmapItem.objects.get(code="DBT-55").title == "كتبه المطوّر"


def test_0018_opens_d21_for_discussion_and_never_decides_it():
    assert _sync18.add_decisions(RoadmapDecision) == ["D-21"]
    assert _sync18.add_decisions(RoadmapDecision) == []
    d21 = RoadmapDecision.objects.get(code="D-21")
    assert (d21.status, d21.decider, d21.decision_date, d21.src) == ("open", "المالك", None, "OWN")
    # موافقةُ المالك منقولةٌ من جلسةٍ أخرى لا مؤكَّدةٌ هنا: يُقال ذلك، ويُنسب العملُ لصاحبته 8061 لا 8033.
    assert "مفتوحاً للنقاش" in d21.recommendation and "8061" in d21.recommendation
    assert "نفت" in d21.recommendation and "2026-09-27" in d21.recommendation
    assert d21.sort_order == _sync18.DECISIONS_FIRST_ORDER == 127


def test_0018_keeps_a_d21_the_owner_already_decided():
    RoadmapDecision.objects.create(code="D-21", title="حسمه المالك", status="decided")
    assert _sync18.add_decisions(RoadmapDecision) == []
    d21 = RoadmapDecision.objects.get(code="D-21")
    assert (d21.status, d21.title) == ("decided", "حسمه المالك")


def test_0018_registers_no_item_for_the_weekly_schedule_prs_before_they_merge():
    prs = [row[4] for row in _sync18.UPDATES] + [row[3] for row in _sync18.NEW_ITEMS]
    assert not any("#577" in pr for pr in prs)
    assert "#577" not in _sync18.CLOSED_BY_PR.values()


def test_0018_does_nothing_on_an_empty_database():
    class _Apps:
        @staticmethod
        def get_model(_app, name):
            return RoadmapDecision if name == "RoadmapDecision" else RoadmapItem

    _sync18.forwards(_Apps, None)
    assert RoadmapItem.objects.count() == 0


def test_0018_forwards_is_idempotent_on_a_seeded_database():
    class _Apps:
        @staticmethod
        def get_model(_app, name):
            return RoadmapDecision if name == "RoadmapDecision" else RoadmapItem

    _seed18()
    _sync18.forwards(_Apps, None)
    snapshot = list(
        RoadmapItem.objects.order_by("code").values_list("code", "status", "progress", "pr", "note")
    )
    _sync18.forwards(_Apps, None)
    assert (
        list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )
        == snapshot
    )
    assert {"N-039", "N-040", "DBT-54", "DBT-55"} <= {code for code, *_ in snapshot}


def test_0018_publishes_no_personal_number_nor_the_temporary_password_scheme():
    text = importlib.util.find_spec("roadmap.migrations.0018_sync_items_2026_09_25").origin
    body = open(text, encoding="utf-8").read()
    # المستودعُ عامّ: لا رقمَ شخصيٍّ ولا نمطَ كلمةِ مرورٍ مؤقّتة في هجرةٍ متتبَّعة.
    assert not __import__("re").search(r"\b\d{11}\b", body)
    assert "كلمة المرور المؤقتة" not in body and "Temp@" not in body


# ── 0019: قراراتُ المالك على VD1..VD8 (2026-09-25) وVI-54 و#571 وN-041 ──

_sync19 = importlib.import_module("roadmap.migrations.0019_owner_decisions_vd_2026_09_25")


class _Apps19:
    @staticmethod
    def get_model(_app, name):
        return RoadmapDecision if name == "RoadmapDecision" else RoadmapItem


def _open_vd(*codes):
    for code in codes or [f"VD{n}" for n in range(1, 9)]:
        RoadmapDecision.objects.create(
            code=code, title=f"قرار {code}", status="open", recommendation="توصية"
        )


def test_0019_decides_all_eight_vd_decisions_including_vd3_and_the_modified_vd4():
    _open_vd()
    assert _sync19.decide(RoadmapDecision) == [f"VD{n}" for n in range(1, 9)]
    assert _sync19.decide(RoadmapDecision) == []
    for code in (f"VD{n}" for n in range(1, 9)):
        d = RoadmapDecision.objects.get(code=code)
        assert (d.status, d.decision_date) == ("decided", _sync19.DAY), code


def test_0019_states_that_a_decision_is_not_an_implementation():
    _open_vd()
    _sync19.decide(RoadmapDecision)
    for code in ("VD1", "VD5", "VD6", "VD7", "VD8"):
        rec = RoadmapDecision.objects.get(code=code).recommendation
        assert "محسومة قرارا ولكن يجب العمل عليها" in rec and "قرارٌ لا تنفيذ" in rec, code
    vd2 = RoadmapDecision.objects.get(code="VD2").recommendation
    assert "أكّده لجلسة الخارطة مباشرةً" in vd2 and "الشطرُ الثاني من VI-37" in vd2
    vd3 = RoadmapDecision.objects.get(code="VD3").recommendation
    assert "لا مراسلةَ لـGCO ولا للوزارة ولا لأحد" in vd3 and "اتّساقٌ لا التزام" in vd3
    # VD4 يحلّ نطاقُه المعدَّل محلَّ توصيته السابقة، وهو قرارٌ لا تنفيذ (VI-11 يبقى مفتوحاً).
    vd4 = RoadmapDecision.objects.get(code="VD4").recommendation
    assert "يحلّ محلّ التوصية السابقة" in vd4 and "بلا فلتر تبييض" in vd4 and "قرارٌ لا تنفيذ" in vd4


def test_0019_keeps_a_decision_the_owner_already_took_or_deferred():
    RoadmapDecision.objects.create(
        code="VD1", title="x", status="decided", recommendation="حسمه المالك"
    )
    RoadmapDecision.objects.create(code="VD5", title="x", status="deferred", recommendation="أجّله")
    assert _sync19.decide(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="VD1").recommendation == "حسمه المالك"
    assert RoadmapDecision.objects.get(code="VD5").status == "deferred"


def test_0019_adds_notes_without_touching_status_or_dates():
    from datetime import date

    _item("LAY-05", "todo", 0, start_date=date(2026, 11, 16), end_date=date(2026, 11, 30))
    for code in ("VI-36", "VI-37", "VI-11", "VI-38", "VI-39", "VI-53", "DBT-36"):
        _item(code, "todo", 0)
    assert _sync19.sync_notes(RoadmapItem) == [
        "VI-36",
        "VI-37",
        "VI-11",
        "VI-38",
        "VI-39",
        "VI-53",
        "LAY-05",
        "DBT-36",
    ]
    assert _sync19.sync_notes(RoadmapItem) == []
    lay05 = RoadmapItem.objects.get(code="LAY-05")
    assert (lay05.status, str(lay05.start_date), str(lay05.end_date)) == (
        "todo",
        "2026-11-16",
        "2026-11-30",
    )
    assert "لم يُغيَّر موعدُه" in lay05.note
    assert "الشطرُ الثاني" in RoadmapItem.objects.get(code="VI-37").note
    # VI-11: VD4 محسومٌ قراراً لا تنفيذاً، وما تحقّقتُ منه في المستودع يُميَّز عمّا نُقل ولم يُقَس.
    vi11 = RoadmapItem.objects.get(code="VI-11")
    assert (
        "logoMaroon.png" in vi11.note
        and "بنقل 8104 ولم أقِسه" in vi11.note
        and "قرارٌ لا تنفيذ" in vi11.note
    )
    assert vi11.status == "todo"


def test_0019_leaves_an_item_the_developer_moved():
    _item("VI-36", "doing", 30)
    assert "VI-36" not in _sync19.sync_notes(RoadmapItem)
    assert RoadmapItem.objects.get(code="VI-36").note == ""


def test_0019_notes_571_on_own19_as_published_and_applied_with_the_measured_numbers():
    _item("OWN-19", "done", 100, pr="#526 #533 #541 #545 #552 #553 #556")
    assert _sync19.sync(RoadmapItem) == ["OWN-19"]
    assert _sync19.sync(RoadmapItem) == []
    own19 = RoadmapItem.objects.get(code="OWN-19")
    assert (own19.status, own19.progress) == ("done", 100)
    assert own19.pr == "#526 #533 #541 #545 #552 #553 #556 #571"
    # نُشر وطُبّق بتأكيد المالك المباشر: القياسُ الفعليّ بعد النشر لا التقدير، والهجرةُ لا رجوعَ لها.
    assert "لا رجوع لها" in own19.note and "منشورٌ ومطبَّق على الإنتاج" in own19.note
    assert (
        "600 ← 592" in own19.note
        and "16 لحسابَي مستخدمَين" in own19.note
        and "0 للمجموعات" in own19.note
    )
    assert "بتأكيد المالك المباشر" in own19.note
    # لا يبقى في الملاحظة أنّه «لا منشور» ولا أنّه ينتظر تأكيداً.
    assert "مدموجٌ لا منشور" not in own19.note and "لا يُنشر إلا" not in own19.note


def test_0019_leaves_own19_the_developer_moved():
    _item("OWN-19", "doing", 70)
    assert _sync19.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="OWN-19").note == ""


def test_0019_registers_the_weekly_schedule_as_in_progress_one_of_three_never_closed():
    assert _sync19.add_in_progress(RoadmapItem) == ["N-041"]
    assert _sync19.add_in_progress(RoadmapItem) == []
    n041 = RoadmapItem.objects.get(code="N-041")
    assert (n041.status, n041.progress, n041.pr, n041.lane, n041.src) == (
        "doing",
        33,
        "#577",
        "backend",
        "NEW",
    )
    assert n041.start_date == _sync19.DAY and n041.end_date is None
    # عدُّ طلباتٍ لا جهد، ولا واجهةَ فيه، وقيدُ النشر قبل تحقّق الأحد، وD-21 مفتوح.
    assert "1/3" in n041.note and "لا يُغلق" in n041.note and "لا واجهةَ فيه" in n041.note
    # نُشر بلا أثرٍ مرئيّ، وتحقّقُه بالاختبارات لا بفحصٍ إنتاجيٍّ حيّ.
    assert "دُمج ونُشر على الإنتاج" in n041.note and "لم يُؤكَّد بعد" not in n041.note
    assert "2026-09-27" in n041.criterion and "D-21 مفتوحٌ للنقاش" in n041.note


def test_0019_keeps_an_n041_the_developer_wrote_first():
    _item("N-041", "todo", 0, title="كتبه المطوّر")
    assert _sync19.add_in_progress(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-041").title == "كتبه المطوّر"


def test_0019_registers_vi54_proposed_open_undated_and_gated():
    assert _sync19.add_items(RoadmapItem) == ["VI-54"]
    assert _sync19.add_items(RoadmapItem) == []
    vi54 = RoadmapItem.objects.get(code="VI-54")
    assert (vi54.status, vi54.progress, vi54.gate, vi54.src, vi54.lane) == (
        "todo",
        0,
        "owner",
        "VI",
        "frontend",
    )
    assert vi54.start_date is None and vi54.end_date is None and vi54.effort == 0.5
    assert (
        vi54.deps == "VD2" and "بنداً مقترَحاً مفتوحاً" in vi54.note and "إذنَه قبل التنفيذ" in vi54.note
    )


def test_0019_keeps_a_vi54_the_developer_wrote_first():
    _item("VI-54", "doing", 20, title="كتبه المطوّر")
    assert _sync19.add_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="VI-54").title == "كتبه المطوّر"


def test_0019_forwards_does_nothing_on_an_empty_database_and_is_idempotent():
    _sync19.forwards(_Apps19, None)
    assert RoadmapItem.objects.count() == 0 and RoadmapDecision.objects.count() == 0
    _open_vd()
    _item("VI-37", "todo", 0)
    _sync19.forwards(_Apps19, None)
    rows = list(
        RoadmapDecision.objects.order_by("code").values_list("code", "status", "recommendation")
    )
    items = list(RoadmapItem.objects.order_by("code").values_list("code", "status", "note"))
    _sync19.forwards(_Apps19, None)
    assert (
        list(
            RoadmapDecision.objects.order_by("code").values_list("code", "status", "recommendation")
        )
        == rows
    )
    assert list(RoadmapItem.objects.order_by("code").values_list("code", "status", "note")) == items
    assert {code for code, *_ in items} == {"VI-37", "N-041", "VI-54"}


def test_0019_publishes_no_personal_number_nor_the_temporary_password_scheme():
    import re

    origin = importlib.util.find_spec(
        "roadmap.migrations.0019_owner_decisions_vd_2026_09_25"
    ).origin
    body = open(origin, encoding="utf-8").read()
    # المستودعُ عامّ: لا رقمَ شخصيٍّ ولا نمطَ كلمةِ مرورٍ مؤقّتة في هجرةٍ متتبَّعة.
    assert not re.search(r"\b\d{11}\b", body)
    assert "كلمة المرور المؤقتة" not in body and "Temp@" not in body


# ── 0020: عائلةُ REP — خطّةُ إصلاح Git والمستودع (2026-09-25) ──

_sync20 = importlib.import_module("roadmap.migrations.0020_git_repo_remediation_plan")


class _Apps20:
    @staticmethod
    def get_model(_app, name):
        from roadmap.models import RoadmapRisk

        return {
            "RoadmapDecision": RoadmapDecision,
            "RoadmapKpi": RoadmapKpi,
            "RoadmapRisk": RoadmapRisk,
        }.get(name, RoadmapItem)


def test_0020_adds_the_23_rep_items_proposed_todo_and_never_closed():
    assert _sync20.add_items(RoadmapItem) == [f"REP-{n:02d}" for n in range(1, 24)]
    assert _sync20.add_items(RoadmapItem) == []
    items = list(RoadmapItem.objects.filter(src="REP").order_by("sort_order"))
    assert len(items) == 23
    assert all((i.status, i.progress, i.src) == ("todo", 0, "REP") for i in items)
    assert all(
        "لم يعتمده المالك" in i.date_basis and i.ref.startswith("shschool-docs") for i in items
    )
    assert all(i.start_date is not None and i.end_date >= i.start_date for i in items)
    assert [i.sort_order for i in items] == list(range(701, 724))
    # بوّابةُ المالك على ما يتوقّف على إذنه أو قراره أو إعدادات حسابه.
    gated = {i.code for i in items if i.gate == "owner"}
    assert {"REP-02", "REP-03", "REP-05", "REP-12", "REP-13", "REP-15", "REP-16"} <= gated
    assert "REP-01" not in gated and "REP-07" not in gated


def test_0020_keeps_a_rep_item_the_developer_wrote_first():
    _item("REP-01", "doing", 40, title="كتبه المطوّر")
    assert "REP-01" not in _sync20.add_items(RoadmapItem)
    assert RoadmapItem.objects.get(code="REP-01").title == "كتبه المطوّر"


def test_0020_adds_the_eleven_kpis_with_a_measured_baseline_only_where_one_exists():
    assert _sync20.add_kpis(RoadmapKpi) == [f"RK{n}" for n in range(1, 12)]
    assert _sync20.add_kpis(RoadmapKpi) == []
    rk1 = RoadmapKpi.objects.get(code="RK1")
    assert (rk1.baseline, rk1.current, rk1.target, rk1.direction) == (287.0, 287.0, 40.0, "down")
    assert rk1.history == [{"d": "2026-09-25", "v": 287.0}] and rk1.measured_at == _sync20.DAY
    # RK4 وRK5 بلا أساسٍ رقميٍّ إلى أن تُبنى أداتاهما: لا قياسَ مختلَق.
    for code in ("RK4", "RK5"):
        k = RoadmapKpi.objects.get(code=code)
        assert (k.baseline, k.current, k.measured_at, k.history) == (None, None, None, [])
        assert k.baseline_text
    assert RoadmapKpi.objects.get(code="RK9").direction == "up"
    assert RoadmapKpi.objects.get(code="RK11").baseline == 4.0
    orders = [
        k.sort_order
        for k in RoadmapKpi.objects.filter(code__startswith="RK").order_by("sort_order")
    ]
    assert orders == list(range(432, 443))


def test_0020_opens_the_eight_decisions_without_deciding_any():
    assert _sync20.add_decisions(RoadmapDecision) == [f"RD{n}" for n in range(1, 9)]
    assert _sync20.add_decisions(RoadmapDecision) == []
    decisions = list(RoadmapDecision.objects.filter(src="REP"))
    assert len(decisions) == 8
    assert all(
        (d.status, d.decision_date, d.decider) == ("open", None, "المالك") for d in decisions
    )
    assert min(d.sort_order for d in decisions) == 128


def test_0020_keeps_a_decision_the_owner_already_took():
    RoadmapDecision.objects.create(
        code="RD3", title="x", status="decided", recommendation="حسمه المالك"
    )
    assert "RD3" not in _sync20.add_decisions(RoadmapDecision)
    assert RoadmapDecision.objects.get(code="RD3").recommendation == "حسمه المالك"


def test_0020_adds_the_eight_risks_once():
    from roadmap.models import RoadmapRisk

    assert _sync20.add_risks(RoadmapRisk) == [f"RR{n}" for n in range(1, 9)]
    assert _sync20.add_risks(RoadmapRisk) == []
    assert min(r.sort_order for r in RoadmapRisk.objects.filter(code__startswith="RR")) == 19


def test_0020_adds_notes_only_and_never_touches_u02_u03_or_dates():
    from datetime import date

    for code, status, progress in (
        ("U-01", "todo", 0),
        ("U-17", "todo", 0),
        ("U-19", "todo", 0),
        ("U-34", "todo", 0),
        ("VI-52", "todo", 0),
        ("U-02", "doing", 50),
        ("U-03", "todo", 0),
    ):
        _item(code, status, progress, start_date=date(2026, 9, 21), end_date=date(2026, 9, 25))
    assert _sync20.sync_notes(RoadmapItem) == ["U-01", "U-17", "U-19", "U-34", "VI-52"]
    assert _sync20.sync_notes(RoadmapItem) == []
    for code in ("U-02", "U-03"):
        # تعديلُهما ينتظر قرارَ المالك RD3 المباشر: لا ملاحظةَ ولا حالةَ ولا تاريخ.
        item = RoadmapItem.objects.get(code=code)
        assert (
            item.note == ""
            and str(item.start_date) == "2026-09-21"
            and str(item.end_date) == "2026-09-25"
        )
    for code in ("U-01", "U-17", "U-19", "U-34", "VI-52"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress) == ("todo", 0) and str(
            item.end_date
        ) == "2026-09-25", code
    assert "railway-predeploy.sh" in RoadmapItem.objects.get(code="U-19").note


def test_0020_leaves_an_item_the_developer_moved():
    _item("U-01", "doing", 30)
    assert "U-01" not in _sync20.sync_notes(RoadmapItem)
    assert RoadmapItem.objects.get(code="U-01").note == ""


def test_0020_annotates_uk7_once_within_the_field_limit_and_keeps_its_baseline():
    RoadmapKpi.objects.create(
        code="UK7",
        lane="sec",
        name="سجلّ",
        baseline=None,
        current=None,
        source="الخطّة الموحّدة K7",
        text_mode=True,
    )
    assert _sync20.sync_kpi_notes(RoadmapKpi) == ["UK7"]
    assert _sync20.sync_kpi_notes(RoadmapKpi) == []
    uk7 = RoadmapKpi.objects.get(code="UK7")
    assert "RK4" in uk7.source and len(uk7.source) <= 255
    assert (uk7.baseline, uk7.current, uk7.text_mode) == (None, None, True)


def test_0020_skips_a_kpi_note_that_would_overflow_the_field():
    RoadmapKpi.objects.create(code="UK7", lane="sec", name="سجلّ", source="ك" * 250)
    assert _sync20.sync_kpi_notes(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="UK7").source == "ك" * 250


def test_0020_forwards_does_nothing_on_an_empty_database_and_is_idempotent():
    _sync20.forwards(_Apps20, None)
    assert RoadmapItem.objects.count() == 0 and RoadmapKpi.objects.count() == 0
    _item("U-01", "todo", 0)
    _sync20.forwards(_Apps20, None)

    def snapshot():
        return (
            RoadmapItem.objects.count(),
            RoadmapKpi.objects.count(),
            RoadmapDecision.objects.count(),
            list(RoadmapItem.objects.filter(code="U-01").values_list("note", flat=True)),
        )

    first = snapshot()
    _sync20.forwards(_Apps20, None)
    assert snapshot() == first
    assert first[:3] == (24, 11, 8)


def test_0020_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0020_git_repo_remediation_plan").origin
    body = open(origin, encoding="utf-8").read()
    # المستودعُ عامّ: لا وصفَ لما تعرّض ولا أين ولا كم، ولا ثغرةً حيّةً بمقياسها، ولا رقماً شخصيّاً ولا بصمةً.
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "#382",
        "غيرُ صفر",
        "كم شخصاً",
        "التاريخ العامّ",
        "بصمات",
        "العروض المخزَّنة",
        "الحادثة",
        "الاثنين 09-28",
        "72 ساعة",
        "كلمةٌ افتراضيّةٌ",
        "رقمٌ حقيقيّ",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)
    assert not re.search(r"\bR2\b", body)
    assert "كلمة المرور المؤقتة" not in body and "Temp@" not in body


# ── 0021: ما اندمج ونُشر بعد #577 و#571 — #572 وM-05 (#579) وDBT-55 (#581) ──

_sync21 = importlib.import_module("roadmap.migrations.0021_sync_items_2026_09_25b")


class _Apps21:
    @staticmethod
    def get_model(_app, name):
        return RoadmapKpi if name == "RoadmapKpi" else RoadmapItem


def _seed21():
    _item("DBT-53", "todo", 0)
    _item("DBT-55", "todo", 0, gate="owner")
    _item("M-05", "todo", 0)
    _item("DBT-36", "todo", 0)


def test_0021_closes_the_three_published_items_and_only_notes_dbt36():
    _seed21()
    assert _sync21.sync(RoadmapItem) == ["DBT-53", "DBT-55", "M-05", "DBT-36"]
    assert _sync21.sync(RoadmapItem) == []
    for code, pr in (("DBT-53", "#572"), ("DBT-55", "#581"), ("M-05", "#579")):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.pr) == ("done", 100, pr), code
        assert "منشورٌ على الإنتاج" in item.note and "main@38181bc" in item.note, code
    dbt36 = RoadmapItem.objects.get(code="DBT-36")
    assert (dbt36.status, dbt36.progress, dbt36.pr) == ("todo", 0, "")
    assert "468.94KB" in dbt36.note and "ولم يُقَس المجموعُ" in dbt36.note


def test_0021_corrects_the_dbt55_estimate_and_lifts_the_owner_gate_only_there():
    _seed21()
    RoadmapItem.objects.filter(code="M-05").update(gate="owner")
    _sync21.sync(RoadmapItem)
    dbt55 = RoadmapItem.objects.get(code="DBT-55")
    assert dbt55.gate == ""
    # التقديرُ «+2px» لم يقع: يُقال ذلك بالقياس، والأرقامُ الرسميّة من CI تُذكر.
    assert "لم يقع" in dbt55.note and "64.8px" in dbt55.note and "2 (0.41%)" in dbt55.note
    assert "كانت بوّابةُ «المالك»" in dbt55.note
    # ولا يُرفع حاجزُ غيره.
    assert RoadmapItem.objects.get(code="M-05").gate == "owner"


def test_0021_states_what_m05_did_not_verify_and_the_real_count():
    _seed21()
    _sync21.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="M-05").note
    assert "9 مواضع فعليّة" in note and "لم يُتحقَّق منه" in note and "+218 بايتاً" in note
    dbt53 = RoadmapItem.objects.get(code="DBT-53").note
    assert "25 نموذجاً" in dbt53 and "4140" in dbt53 and "2243" in dbt53 and "857" in dbt53


def test_0021_leaves_an_item_the_developer_moved():
    _item("M-05", "doing", 40)
    assert "M-05" not in _sync21.sync(RoadmapItem)
    m05 = RoadmapItem.objects.get(code="M-05")
    assert (m05.status, m05.progress, m05.note) == ("doing", 40, "")


def test_0021_fills_mk9_once_with_a_history_point_and_keeps_a_measured_kpi():
    RoadmapKpi.objects.create(
        code="MK9",
        lane="mobile",
        name="مواضعُ 100vh بلا dvh",
        baseline_text="6–8",
        source="خطّة الجوال",
        text_mode=True,
    )
    RoadmapKpi.objects.create(
        code="MK1", lane="mobile", name="x", current=0.2, measured_at=_sync21.DAY, text_mode=True
    )
    assert _sync21.first_readings(RoadmapKpi) == ["MK9"]
    assert _sync21.first_readings(RoadmapKpi) == []
    mk9 = RoadmapKpi.objects.get(code="MK9")
    assert (mk9.current, mk9.measured_at) == (0.0, _sync21.DAY)
    assert mk9.history == [{"d": "2026-09-25", "v": 0.0}] and "test_dynamic_viewport" in mk9.source
    assert mk9.baseline_text == "6–8" and mk9.text_mode is True
    assert RoadmapKpi.objects.get(code="MK1").current == 0.2


def test_0021_never_overwrites_a_kpi_the_developer_already_measured():
    RoadmapKpi.objects.create(
        code="MK9",
        lane="mobile",
        name="x",
        current=3.0,
        measured_at=_sync21.DAY,
        source="ميدانيّ",
        text_mode=True,
    )
    assert _sync21.first_readings(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="MK9").current == 3.0


def test_0021_keeps_the_kpi_source_within_the_field_limit():
    RoadmapKpi.objects.create(code="MK9", lane="mobile", name="x", source="ك" * 250, text_mode=True)
    assert _sync21.first_readings(RoadmapKpi) == ["MK9"]
    mk9 = RoadmapKpi.objects.get(code="MK9")
    assert mk9.source == "ك" * 250 and mk9.current == 0.0


def test_0021_forwards_does_nothing_on_an_empty_database_and_is_idempotent():
    _sync21.forwards(_Apps21, None)
    assert RoadmapItem.objects.count() == 0
    _seed21()
    RoadmapKpi.objects.create(code="MK9", lane="mobile", name="x", source="خطّة", text_mode=True)
    _sync21.forwards(_Apps21, None)

    def snapshot():
        return (
            list(
                RoadmapItem.objects.order_by("code").values_list(
                    "code", "status", "progress", "pr", "gate", "note"
                )
            ),
            list(RoadmapKpi.objects.values_list("code", "current", "history", "source")),
        )

    first = snapshot()
    _sync21.forwards(_Apps21, None)
    assert snapshot() == first


def test_0021_registers_m05b_as_a_proposed_open_item_without_dates():
    assert _sync21.add_proposed(RoadmapItem) == ["M-05b"]
    assert _sync21.add_proposed(RoadmapItem) == []
    m05b = RoadmapItem.objects.get(code="M-05b")
    assert (m05b.status, m05b.progress, m05b.lane, m05b.src, m05b.deps) == (
        "todo",
        0,
        "mobile",
        "M",
        "M-05",
    )
    assert m05b.start_date is None and m05b.end_date is None and m05b.gate == ""
    assert "مقترَحاً مفتوحاً" in m05b.note and "8 ← 0" in m05b.criterion and m05b.sort_order == 724


def test_0021_keeps_an_m05b_the_developer_wrote_first():
    _item("M-05b", "doing", 20, title="كتبه المطوّر")
    assert _sync21.add_proposed(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="M-05b").title == "كتبه المطوّر"


def test_0021_publishes_no_personal_number_and_never_adds_rep01():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0021_sync_items_2026_09_25b").origin
    body = open(origin, encoding="utf-8").read()
    assert not re.search(r"\b\d{11}\b", body) and not re.search(r"\b[0-9a-f]{40}\b", body)
    # REP-01 ينتظر قياسَه الفعليّ من جلسة Git: لا يُغلق هنا.
    assert "REP-01" not in [row[0] for row in _sync21.UPDATES]


# ── 0022: #583 الشعار — تنفيذٌ جزئيٌّ لـVI-11 وقرارِ VD4 ──

_sync22 = importlib.import_module("roadmap.migrations.0022_sync_items_2026_09_25c")


class _Apps22:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapKpi": RoadmapKpi, "RoadmapDecision": RoadmapDecision}.get(name, RoadmapItem)


def test_0022_moves_vi11_to_doing_at_50_with_the_derivation_and_never_closes_it():
    from datetime import date

    _item("VI-11", "todo", 0, start_date=date(2026, 11, 2), end_date=date(2026, 11, 4))
    assert _sync22.sync(RoadmapItem) == ["VI-11"]
    assert _sync22.sync(RoadmapItem) == []
    vi11 = RoadmapItem.objects.get(code="VI-11")
    assert (vi11.status, vi11.progress, vi11.pr) == ("doing", 50, "#583")
    # الموعدُ لم يُغيَّر، والنسبةُ منسوبةٌ لحسابٍ صريح، والمعيارُ غيرُ المتحقّق لا يُحتسب تقدّماً.
    assert (str(vi11.start_date), str(vi11.end_date)) == ("2026-11-02", "2026-11-04")
    note = vi11.note
    assert "اشتقاقُ 8104 بحسابٍ صريح" in note and "0 من 4" in note
    assert "34,167" in note and "تقديرٌ لم يُقَس على الإنتاج" in note
    assert "منشورٌ على الإنتاج" in note and "main@6087da6" in note and "لم يُنشر بعدُ" not in note
    assert "لم يُعاين" in note and "الباقي" in note


def test_0022_leaves_vi11_the_developer_moved():
    _item("VI-11", "doing", 20)
    assert _sync22.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="VI-11").note == ""


def test_0022_fills_vk39_once_with_the_measured_zero_and_keeps_its_texts():
    RoadmapKpi.objects.create(
        code="V-K39",
        lane="frontend",
        name="نسخُ الشعار الرسميّة وفلاترُ التبييض",
        baseline_text="0 نسخة · 4 فلاتر",
        target_text="SVG + معكوس · 0 فلتر",
        direction="down",
        source="خطّةُ إصلاح الهويّة (جلسة 8104، 2026-09-24)",
        text_mode=True,
    )
    assert _sync22.first_readings(RoadmapKpi) == ["V-K39"]
    assert _sync22.first_readings(RoadmapKpi) == []
    k = RoadmapKpi.objects.get(code="V-K39")
    assert (k.current, k.measured_at, k.unit) == (0.0, _sync22.DAY, "count")
    assert k.history == [{"d": "2026-09-25", "v": 0.0}] and k.text_mode is True
    assert k.baseline_text == "0 نسخة · 4 فلاتر" and k.target_text == "SVG + معكوس · 0 فلتر"
    # ملاحظةُ المصدر تدخل كاملةً ضمن الحدّ 255 (لا تُسقَط بالتجاوز).
    assert (
        "فلاترُ التبييض 0 (كانت 4)" in k.source
        and "لا ملفّ رسميّ" in k.source
        and len(k.source) <= 255
    )


def test_0022_never_overwrites_a_measured_vk39():
    RoadmapKpi.objects.create(
        code="V-K39", lane="frontend", name="x", current=2.0, measured_at=_sync22.DAY
    )
    assert _sync22.first_readings(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="V-K39").current == 2.0


def test_0022_notes_vd4_as_partly_done_without_changing_its_status():
    RoadmapDecision.objects.create(
        code="VD4", title="x", status="decided", recommendation="حسمه المالك"
    )
    assert _sync22.annotate_decisions(RoadmapDecision) == ["VD4"]
    assert _sync22.annotate_decisions(RoadmapDecision) == []
    vd4 = RoadmapDecision.objects.get(code="VD4")
    assert vd4.status == "decided" and "نُفِّذ جزءٌ منه بـ#583" in vd4.recommendation
    assert vd4.recommendation.startswith("حسمه المالك")


def test_0022_does_not_touch_a_vd4_that_is_not_decided():
    RoadmapDecision.objects.create(code="VD4", title="x", status="open", recommendation="مفتوح")
    assert _sync22.annotate_decisions(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="VD4").recommendation == "مفتوح"


def test_0022_forwards_does_nothing_on_an_empty_database_and_is_idempotent():
    _sync22.forwards(_Apps22, None)
    assert RoadmapItem.objects.count() == 0
    _item("VI-11", "todo", 0)
    RoadmapKpi.objects.create(code="V-K39", lane="frontend", name="x", source="خطّة", text_mode=True)
    RoadmapDecision.objects.create(code="VD4", title="x", status="decided", recommendation="حسمه")
    _sync22.forwards(_Apps22, None)

    def snapshot():
        return (
            list(RoadmapItem.objects.values_list("code", "status", "progress", "pr", "note")),
            list(RoadmapKpi.objects.values_list("code", "current", "history", "source")),
            list(RoadmapDecision.objects.values_list("code", "status", "recommendation")),
        )

    first = snapshot()
    _sync22.forwards(_Apps22, None)
    assert snapshot() == first


def test_0022_publishes_no_personal_number_and_no_school_name():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0022_sync_items_2026_09_25c").origin
    body = open(origin, encoding="utf-8").read()
    bs = chr(92)
    assert not re.search(bs + "b" + bs + "d{11}" + bs + "b", body)
    assert not re.search(bs + "b[0-9a-f]{40}" + bs + "b", body)
    # اسمُ المدرسة الفعليّ يرد في نصّ طلب #583 لا في هجرةٍ عامّة.
    assert "الشحانية" not in body


# ── 0023: REP-04 (#588) وREP-01 (بعمليّة) وRK6 = 0 والدَّين DBT-56 ──

_sync23 = importlib.import_module("roadmap.migrations.0023_sync_items_2026_09_25d")


class _Apps23:
    @staticmethod
    def get_model(_app, name):
        return RoadmapKpi if name == "RoadmapKpi" else RoadmapItem


def _seed23():
    _item("REP-04", "todo", 0)
    _item("REP-01", "todo", 0)
    _item("REP-03", "todo", 0, gate="owner")


def test_0023_closes_rep04_by_its_pr_and_rep01_by_an_operation():
    _seed23()
    assert _sync23.sync(RoadmapItem) == ["REP-04", "REP-01", "REP-03"]
    assert _sync23.sync(RoadmapItem) == []
    rep04 = RoadmapItem.objects.get(code="REP-04")
    assert (rep04.status, rep04.progress, rep04.pr) == ("done", 100, "#588")
    assert (
        "4 فاشلة و2 ناجحة" in rep04.note
        and "RK6 من 2 إلى 0" in rep04.note
        and "DBT-56" in rep04.note
    )
    # نُشر ضمن main@db33f87 بإخطار جلسة النشر: لا تبقى عبارةُ «يُنشر لاحقاً».
    assert "منشورٌ على الإنتاج" in rep04.note and "main@db33f87" in rep04.note
    assert "فيُنشر في دورةٍ لاحقة" not in rep04.note and "main@6087da6" not in rep04.note
    rep01 = RoadmapItem.objects.get(code="REP-01")
    assert (rep01.status, rep01.progress, rep01.pr) == ("done", 100, "")
    assert "بعمليّةٍ لا بطلب دمج" in rep01.note and "طابقت مراجعَ الحزمة كلَّها" in rep01.note
    assert "RK2 لا يتغيّر قبل REP-05" in rep01.note
    assert "آخر 14 نسخة" in rep01.note and "02:00" in rep01.note and "لم يصلني" not in rep01.note


def test_0023_moves_rep03_to_60_by_the_sessions_explicit_count_and_keeps_the_owner_gate():
    _seed23()
    _sync23.sync(RoadmapItem)
    rep03 = RoadmapItem.objects.get(code="REP-03")
    assert (rep03.status, rep03.progress, rep03.gate) == ("doing", 60, "owner")
    # النسبةُ منسوبةٌ لحسابٍ صريح (3 من 5 متساوية الوزن) وما بقي بيد المالك.
    assert "خمسُ خطواتٍ متساوية الوزن" in rep03.note and "منجزٌ منها ثلاث" in rep03.note
    assert (
        "0 من 3" in rep03.note
        and "ينفّذه المالكُ بنفسه" in rep03.note
        and "البوّابةُ «المالك» باقية" in rep03.note
    )


def test_0023_leaves_an_item_the_developer_moved():
    _item("REP-04", "doing", 30)
    assert "REP-04" not in _sync23.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="REP-04").note == ""


def test_0023_sets_rk6_to_zero_keeping_the_baseline_and_replacing_todays_point():
    RoadmapKpi.objects.create(
        code="RK6",
        lane="sec",
        name="x",
        baseline=2.0,
        current=2.0,
        target=0.0,
        measured_at=_sync23.DAY,
        history=[{"d": "2026-09-25", "v": 2.0}],
        source="مراجعةُ workflows",
    )
    assert _sync23.sync_kpis(RoadmapKpi) == ["RK6"]
    assert _sync23.sync_kpis(RoadmapKpi) == []
    rk6 = RoadmapKpi.objects.get(code="RK6")
    assert (rk6.baseline, rk6.current) == (2.0, 0.0)
    # قياسُ اليوم يستبدل نقطةَ اليوم لا يضيف نقطةً ثانيةً بالتاريخ نفسه.
    assert (
        rk6.history == [{"d": "2026-09-25", "v": 0.0}]
        and "#588" in rk6.source
        and len(rk6.source) <= 255
    )


def test_0023_leaves_an_rk6_the_developer_remeasured():
    RoadmapKpi.objects.create(
        code="RK6", lane="sec", name="x", baseline=2.0, current=1.0, measured_at=_sync23.DAY
    )
    assert _sync23.sync_kpis(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="RK6").current == 1.0


def test_0023_registers_dbt56_open_undated_and_without_a_pr():
    assert _sync23.add_debts(RoadmapItem) == ["DBT-56"]
    assert _sync23.add_debts(RoadmapItem) == []
    dbt56 = RoadmapItem.objects.get(code="DBT-56")
    assert (dbt56.status, dbt56.progress, dbt56.pr, dbt56.src, dbt56.lane) == (
        "todo",
        0,
        "",
        "DBT",
        "backend",
    )
    assert dbt56.start_date is None and dbt56.end_date is None and dbt56.sort_order == 725
    assert "2 ← 0" in dbt56.criterion and "26 ← 0" in dbt56.criterion and "توثيقٍ" in dbt56.note


def test_0023_keeps_a_dbt56_the_developer_wrote_first():
    _item("DBT-56", "doing", 10, title="كتبه المطوّر")
    assert _sync23.add_debts(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="DBT-56").title == "كتبه المطوّر"


def test_0023_forwards_does_nothing_on_an_empty_database_and_is_idempotent():
    _sync23.forwards(_Apps23, None)
    assert RoadmapItem.objects.count() == 0
    _seed23()
    RoadmapKpi.objects.create(
        code="RK6",
        lane="sec",
        name="x",
        baseline=2.0,
        current=2.0,
        measured_at=_sync23.DAY,
        source="مراجعة",
    )
    _sync23.forwards(_Apps23, None)

    def snapshot():
        return (
            list(
                RoadmapItem.objects.order_by("code").values_list(
                    "code", "status", "progress", "pr", "note"
                )
            ),
            list(RoadmapKpi.objects.values_list("code", "current", "history", "source")),
        )

    first = snapshot()
    _sync23.forwards(_Apps23, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code="DBT-56").exists()


def test_0023_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0023_sync_items_2026_09_25d").origin
    body = open(origin, encoding="utf-8").read()
    bs = chr(92)
    assert not re.search(bs + "b" + bs + "d{11}" + bs + "b", body)
    assert not re.search(bs + "b[0-9a-f]{40}" + bs + "b", body)
    # لا وصفَ لما كان يخفيه الفحصُ ولا لتاريخ ضعفه ولا أسماءَ خطواتٍ حسّاسة ولا بصمات.
    banned = (
        "Security Summary",
        "منذ 2026-09-1",
        "بصمات",
        "الحادثة",
        "FERNET",
        ".zip",
        "aaaa",
        "كم شخصاً",
        "27 issues",
    )
    assert [term for term in banned if term in body] == []


# ── 0024: #589 — SCH-10 مؤشّرُ تركّز الاستثناءات (50% لا منجَز) ──

_sync24 = importlib.import_module("roadmap.migrations.0024_sync_items_2026_09_25e")


class _Apps24:
    @staticmethod
    def get_model(_app, _name):
        return RoadmapItem


def test_0024_closes_sch10_at_100_once_both_criteria_are_met_keeping_the_50_history():
    from datetime import date

    _item("SCH-10", "todo", 0, start_date=date(2026, 9, 28), end_date=date(2026, 10, 2))
    assert _sync24.sync(RoadmapItem) == ["SCH-10"]
    assert _sync24.sync(RoadmapItem) == []
    sch10 = RoadmapItem.objects.get(code="SCH-10")
    assert (sch10.status, sch10.progress, sch10.pr) == ("done", 100, "#589")
    # الموعدُ لم يُغيَّر، والمعياران تحقّقا (الأساسُ حُفظ بإذن المالك)، وما كان 50% يُذكر تاريخاً.
    assert (str(sch10.start_date), str(sch10.end_date)) == ("2026-09-28", "2026-10-02")
    note = sch10.note
    assert "تحقّق معيارا الإغلاق" in note and "(100 + 0) / 2" in note and "كان البند 50%" in note
    assert "15007906" in note and "= **2**" in note and "الأسسُ 5 ← 6" in note
    # عرضٌ لا حكم: لا يدخل الدرجة، ولا تغيّرَ في SK*.
    assert "عرضٌ لا حكم" in note and "ولا تغيّرَ في SK*" in note


def test_0024_records_the_owner_pinning_of_the_new_baseline_as_done_not_as_pending():
    _item("SCH-10", "todo", 0)
    _sync24.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="SCH-10").note
    assert (
        "ثُبِّت الأساسُ الجديد بقرار المالك" in note
        and "ثبّت الأساس الجديد" in note
        and "d37abbc3" in note
    )
    assert "ويمكن إعادةُ تثبيته" in note
    assert "لم يُثبَّت الأساسُ الجديد" not in note and "ولم يُتَّخذ" not in note


def test_0024_states_it_was_published_on_production():
    _item("SCH-10", "todo", 0)
    _sync24.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="SCH-10").note
    assert (
        "منشورٌ على الإنتاج" in note and "main@db33f87" in note and "فيُنشر في دورةٍ لاحقة" not in note
    )


def test_0024_notes_the_current_approved_generation_on_sch08_without_moving_it():
    _item("SCH-08", "doing", 90)
    assert _sync24.sync(RoadmapItem) == ["SCH-08"]
    assert _sync24.sync(RoadmapItem) == []
    sch08 = RoadmapItem.objects.get(code="SCH-08")
    assert (sch08.status, sch08.progress) == ("doing", 90)
    assert "15007906" in sch08.note and "c2dba53a" in sch08.note and "2026-09-27" in sch08.note


def test_0024_leaves_sch10_the_developer_moved():
    _item("SCH-10", "doing", 20)
    assert _sync24.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="SCH-10").note == ""


def test_0024_registers_sch19_as_a_proposed_open_item_without_dates_after_the_owner_confirmed():
    assert _sync24.add_proposed(RoadmapItem) == ["SCH-19"]
    assert _sync24.add_proposed(RoadmapItem) == []
    sch19 = RoadmapItem.objects.get(code="SCH-19")
    assert (sch19.status, sch19.progress, sch19.lane, sch19.src, sch19.deps) == (
        "todo",
        0,
        "backend",
        "SCH",
        "SCH-08",
    )
    assert (
        sch19.start_date is None
        and sch19.end_date is None
        and sch19.gate == ""
        and sch19.sort_order == 619
    )
    # يغيّر التوليد فيُقاس على نسخة الإنتاج قبل الدمج، ولا يبدأ قبل تحقّق الأحد.
    assert (
        "يغيّر التوليد" in sch19.note and "2026-09-27" in sch19.note and "24 يومَ معلّمٍ" in sch19.note
    )
    assert "معاملةٌ تُتراجع" in sch19.criterion


def test_0024_keeps_a_sch19_the_developer_wrote_first():
    _item("SCH-19", "doing", 10, title="كتبه المطوّر")
    assert _sync24.add_proposed(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="SCH-19").title == "كتبه المطوّر"


def test_0024_forwards_does_nothing_on_an_empty_database_and_is_idempotent():
    _sync24.forwards(_Apps24, None)
    assert RoadmapItem.objects.count() == 0
    _item("SCH-10", "todo", 0)
    _sync24.forwards(_Apps24, None)
    first = list(RoadmapItem.objects.values_list("code", "status", "progress", "pr", "note"))
    _sync24.forwards(_Apps24, None)
    assert (
        list(RoadmapItem.objects.values_list("code", "status", "progress", "pr", "note")) == first
    )


def test_0024_publishes_no_personal_number_and_no_hash():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0024_sync_items_2026_09_25e").origin
    body = open(origin, encoding="utf-8").read()
    bs = chr(92)
    assert not re.search(bs + "b" + bs + "d{11}" + bs + "b", body)
    assert not re.search(bs + "b[0-9a-f]{40}" + bs + "b", body)


# ── 0025: إعادةُ قياس SK1..SK5 على التوليد المعتمد الآن 15007906 ──

_sync25 = importlib.import_module("roadmap.migrations.0025_sync_kpis_2026_09_25")

_SK25 = {
    "SK1": (7.0, 12.0),
    "SK2": (99.3, 98.2),
    "SK3": (6.1, 17.9),
    "SK4": (22.8, 26.0),
    "SK5": (2.0, 0.0),
}


class _Apps25:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapKpi": RoadmapKpi, "RoadmapDecision": RoadmapDecision}.get(name, RoadmapItem)


def _seed_sk25():
    for code, (current, baseline) in _SK25.items():
        RoadmapKpi.objects.create(
            code=code,
            lane="backend",
            name=code,
            baseline=baseline,
            current=current,
            measured_at=_sync25.PREVIOUS,
            history=[{"d": "2026-09-24", "v": current}],
            source="تدقيقُ الجدول الحيّ 2026-09-24 (جلسة الجدولة) (الإنتاج بعد اعتماد c2dba53a)",
        )


def test_0025_records_the_remeasurement_keeping_the_baselines_and_appending_a_history_point():
    _seed_sk25()
    assert _sync25.sync_kpis(RoadmapKpi) == ["SK1", "SK2", "SK3", "SK4", "SK5"]
    assert _sync25.sync_kpis(RoadmapKpi) == []
    values = {k.code: k.current for k in RoadmapKpi.objects.all()}
    assert values == {"SK1": 7.0, "SK2": 99.3, "SK3": 6.9, "SK4": 23.6, "SK5": 2.0}
    for k in RoadmapKpi.objects.all():
        assert k.baseline == _SK25[k.code][1], k.code
        assert k.measured_at == _sync25.DAY, k.code
        # نقطةُ الأمس باقية ونقطةُ اليوم أُضيفت (حتى لو تساوت القيمتان).
        assert [p["d"] for p in k.history] == ["2026-09-24", "2026-09-25"], k.code
        assert "15007906" in k.source and len(k.source) <= 255, k.code


def test_0025_warns_that_the_sk3_rise_is_the_definition_flaw_not_a_real_regression():
    _seed_sk25()
    _sync25.sync_kpis(RoadmapKpi)
    sk3 = RoadmapKpi.objects.get(code="SK3")
    assert "SCH-19" in sk3.source and "≈1.7%" in sk3.source and "يعدّ المزدوجةَ تتابعاً" in sk3.source


def test_0025_attributes_the_sk4_cause_to_the_session_as_probable_not_proven():
    _seed_sk25()
    _sync25.sync_kpis(RoadmapKpi)
    sk4 = RoadmapKpi.objects.get(code="SK4")
    assert "سببٌ مرجَّحٌ لـ8033" in sk4.source and "#564" in sk4.source


def test_0025_leaves_a_kpi_the_developer_remeasured():
    _seed_sk25()
    RoadmapKpi.objects.filter(code="SK4").update(current=20.0)
    assert "SK4" not in _sync25.sync_kpis(RoadmapKpi)
    assert RoadmapKpi.objects.get(code="SK4").current == 20.0


def test_0025_never_writes_an_overflowing_source_but_still_records_the_value():
    RoadmapKpi.objects.create(
        code="SK3",
        lane="backend",
        name="x",
        baseline=17.9,
        current=6.1,
        measured_at=_sync25.PREVIOUS,
        source="ك" * 250,
    )
    assert _sync25.sync_kpis(RoadmapKpi) == ["SK3"]
    sk3 = RoadmapKpi.objects.get(code="SK3")
    assert sk3.source == "ك" * 250 and sk3.current == 6.9


def test_0025_notes_sch11_without_moving_it_and_leaves_the_decision_to_the_owner():
    _item("SCH-11", "doing", 15)
    assert _sync25.sync_notes(RoadmapItem) == ["SCH-11"]
    assert _sync25.sync_notes(RoadmapItem) == []
    sch11 = RoadmapItem.objects.get(code="SCH-11")
    assert (sch11.status, sch11.progress) == ("doing", 15)
    assert "23.6%" in sch11.note and "قرارُ مالكٍ" in sch11.note and "لا يُتَّخذ هنا" in sch11.note
    assert "مؤشِّرٌ لا إثبات" in sch11.note


def test_0025_closes_rep03_by_the_neutral_sentence_and_lifts_its_owner_gate():
    _item("REP-03", "doing", 60, gate="owner")
    assert _sync25.sync(RoadmapItem) == ["REP-03"]
    assert _sync25.sync(RoadmapItem) == []
    rep03 = RoadmapItem.objects.get(code="REP-03")
    assert (rep03.status, rep03.progress, rep03.gate) == ("done", 100, "")
    # الجملةُ المحايدة كما أرسلتها جلسةُ Git: بلا أسماء متغيّراتٍ ولا أعدادٍ ولا تفاصيل.
    assert "قورنت البصماتُ المسجَّلة بالإنتاج في الخدمات الثلاث؛ لا تطابق" in rep03.note
    assert "خمسُ خطواتٍ من خمس" in rep03.note and "شغّله المالكُ بنفسه" in rep03.note


def test_0025_adds_the_lay03_note_and_pr_tokens_without_moving_its_state_or_dates():
    from datetime import date

    _item(
        "LAY-03",
        "doing",
        50,
        pr="#532 #539 #543",
        start_date=date(2026, 10, 19),
        end_date=date(2026, 11, 6),
    )
    assert _sync25.sync(RoadmapItem) == ["LAY-03"]
    assert _sync25.sync(RoadmapItem) == []
    lay03 = RoadmapItem.objects.get(code="LAY-03")
    assert (lay03.status, lay03.progress, lay03.pr) == ("doing", 50, "#532 #539 #543 #567 #585")
    assert (str(lay03.start_date), str(lay03.end_date)) == ("2026-10-19", "2026-11-06")
    note = lay03.note
    assert "لا @container، ويبقى ADR-0005 D3" in note and "«مقترح» مقدَّمٌ لاعتماد المالك" in note
    # #585 منشورٌ بإخطار جلسة النشر، و#587 مدموجٌ غيرُ منشور، و#586 قيد الطابور لم يندمج.
    assert "منشورٌ على الإنتاج main@7f7241e" in note and "#586 قيد الطابور" in note
    assert "#587 مدموجٌ (b46534f6" in note and "غيرُ منشورٍ بعدُ" in note
    assert "لم يُنشر بعد" not in note
    assert "لم تُغيَّر حالةُ البند ولا تقدّمُه ولا موعدُه" in note


def test_0025_leaves_a_lay03_the_developer_moved():
    _item("LAY-03", "done", 100)
    assert _sync25.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="LAY-03").note == ""


def test_0025_closes_vi54_by_592_lifting_the_owner_gate_and_saying_it_is_unpublished():
    _item("VI-54", "todo", 0, gate="owner")
    assert _sync25.sync(RoadmapItem) == ["VI-54"]
    assert _sync25.sync(RoadmapItem) == []
    vi54 = RoadmapItem.objects.get(code="VI-54")
    assert (vi54.status, vi54.progress, vi54.pr, vi54.gate) == ("done", 100, "#592", "")
    note = vi54.note
    assert "منشورٌ على الإنتاج ضمن main@9acf2e1" in note and "غيرُ منشور" not in note
    # ما لم يُقَس يُقال، والحارسُ باسمه، ولا يُدَّعى فحصٌ على الجوّال.
    assert "لم يُقَس" in note and "الإدارةُ على الجوال" in note
    assert "test_the_admin_is_day_by_default_and_never_reads_the_system_theme" in note


def test_0025_leaves_a_vi54_the_developer_moved():
    _item("VI-54", "doing", 30, gate="owner")
    assert _sync25.sync(RoadmapItem) == []
    vi54 = RoadmapItem.objects.get(code="VI-54")
    assert (vi54.status, vi54.gate, vi54.note) == ("doing", "owner", "")


def test_0025_adds_the_591_progress_note_on_dbt44_keeping_it_closed_and_unpublished():
    _item("DBT-44", "done", 100, pr="#576")
    assert _sync25.sync(RoadmapItem) == ["DBT-44"]
    assert _sync25.sync(RoadmapItem) == []
    dbt44 = RoadmapItem.objects.get(code="DBT-44")
    assert (dbt44.status, dbt44.progress, dbt44.pr) == ("done", 100, "#576 #591")
    note = dbt44.note
    assert (
        "1 من 491 (0.2%)" in note
        and "منشورٌ على الإنتاج ضمن main@9acf2e1" in note
        and "DBT-45" in note
    )
    assert "غيرُ منشور" not in note


def test_0025_leaves_a_dbt44_the_developer_reopened():
    _item("DBT-44", "doing", 50)
    assert "DBT-44" not in _sync25.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="DBT-44").note == ""


def test_0025_registers_lay08_as_a_proposed_open_umbrella_without_dates_or_a_closed_state():
    assert _sync25.add_proposed(RoadmapItem) == ["LAY-08"]
    assert _sync25.add_proposed(RoadmapItem) == []
    lay08 = RoadmapItem.objects.get(code="LAY-08")
    assert (lay08.status, lay08.progress, lay08.lane, lay08.src, lay08.deps) == (
        "todo",
        0,
        "frontend",
        "LAY",
        "LAY-03",
    )
    assert (
        lay08.start_date is None
        and lay08.end_date is None
        and lay08.gate == ""
        and lay08.sort_order == 730
    )
    # القائمةُ الأحدَ عشرَ كلُّها في الملاحظة، ومنسوبةٌ لقياس 8101، وفيها القراران للمالك.
    note = lay08.note
    for marker in ("(1)", "(2)", "(3)", "(4)", "(5)", "(6)", "(7)", "(8)", "(9)", "(10)", "(11)"):
        assert marker in note, marker
    assert "8101" in note and "ولم تُصلَح" in note and "D-23" in note and "D-24" in note


def test_0025_keeps_a_lay08_the_developer_wrote_first():
    _item("LAY-08", "doing", 10, title="كتبه المطوّر")
    assert _sync25.add_proposed(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="LAY-08").title == "كتبه المطوّر"


def test_0025_opens_d22_d23_d24_for_the_owner_without_deciding_any():
    assert _sync25.add_decisions(RoadmapDecision) == ["D-22", "D-23", "D-24"]
    assert _sync25.add_decisions(RoadmapDecision) == []
    decisions = {d.code: d for d in RoadmapDecision.objects.all()}
    assert all(
        (d.status, d.decision_date, d.decider) == ("open", None, "المالك")
        for d in decisions.values()
    )
    assert [decisions[c].sort_order for c in ("D-22", "D-23", "D-24")] == [136, 137, 138]
    # D-22 يحجب M-04 ويخيّر بين البقاء والتبديل بعد رؤيته على آيفون؛ وD-23/D-24 يحجبان LAY-08.
    assert decisions["D-22"].blocks == "M-04" and "black-translucent" in decisions["D-22"].options
    assert decisions["D-23"].blocks == "LAY-08" and "2026-09-06" in decisions["D-23"].title
    assert decisions["D-24"].blocks == "LAY-08" and "fitNoscroll" in decisions["D-24"].options
    # لا توصيةَ تُخترع: النصُّ يقول ذلك صراحةً.
    assert all("لا توصيةَ" in d.recommendation for d in decisions.values())


def test_0025_keeps_a_decision_the_owner_already_took():
    RoadmapDecision.objects.create(
        code="D-22", title="x", status="decided", recommendation="حسمه المالك"
    )
    assert "D-22" not in _sync25.add_decisions(RoadmapDecision)
    assert RoadmapDecision.objects.get(code="D-22").recommendation == "حسمه المالك"


def test_0025_closes_m04_by_594_keeping_the_open_owner_decision_and_the_unverified_device():
    _item("M-04", "doing", 40, pr="#549")
    assert _sync25.sync(RoadmapItem) == ["M-04"]
    assert _sync25.sync(RoadmapItem) == []
    m04 = RoadmapItem.objects.get(code="M-04")
    assert (m04.status, m04.progress, m04.pr) == ("done", 100, "#549 #594")
    note = m04.note
    assert (
        "منشورٌ على الإنتاج ضمن main@9acf2e1" in note
        and "لم يُتحقَّق منه" in note
        and "جهازٌ حقيقيّ" in note
    )
    assert (
        "مراجعةُ جهازٍ حقيقيّ" in note and "بنداً معلَّقاً على المالك" in note and "غيرُ منشور" not in note
    )
    assert "قرارٌ مفتوحٌ للمالك" in note and "black-translucent" in note and "+703 بايتاً" in note


def test_0025_moves_own23_to_30_as_the_sessions_suggestion_not_a_measurement_and_keeps_the_gate():
    _item("OWN-23", "todo", 0, gate="owner")
    assert _sync25.sync(RoadmapItem) == ["OWN-23"]
    assert _sync25.sync(RoadmapItem) == []
    own23 = RoadmapItem.objects.get(code="OWN-23")
    assert (own23.status, own23.progress, own23.pr, own23.gate) == ("doing", 30, "#593", "owner")
    note = own23.note
    assert (
        "الشقُّ الأوّل فقط" in note
        and "لا يُغلق البند" in note
        and "اقتراحُ 8096" in note
        and "لا قياس" in note
    )
    assert "لا نصَّ ولا معرّفاً" in note and "منشورٌ على الإنتاج ضمن main@9acf2e1" in note
    assert (
        "لم يُعاين /admin/ مرسوماً" in note
        and "بناءَ بطاقة النسخ الاحتياطيّ" in note
        and "لم تُدفع" in note
    )
    assert "غيرُ منشور" not in note


def test_0025_records_mk8_yes_as_one_with_a_history_point_once():
    RoadmapKpi.objects.create(
        code="MK8",
        lane="mobile",
        name="viewport-fit=cover",
        baseline_text="لا",
        target_text="نعم (P0: نعم)",
        source="خطّة الجوال K8",
        text_mode=True,
    )
    assert _sync25.first_readings(RoadmapKpi) == ["MK8"]
    assert _sync25.first_readings(RoadmapKpi) == []
    mk8 = RoadmapKpi.objects.get(code="MK8")
    assert (mk8.current, mk8.measured_at) == (1.0, _sync25.DAY)
    assert (
        mk8.history == [{"d": "2026-09-25", "v": 1.0}]
        and "1 = نعم" in mk8.source
        and len(mk8.source) <= 255
    )
    assert (mk8.baseline_text, mk8.target_text) == ("لا", "نعم (P0: نعم)")


def test_0025_never_overwrites_a_measured_mk8():
    RoadmapKpi.objects.create(
        code="MK8", lane="mobile", name="x", current=0.0, measured_at=_sync25.DAY
    )
    assert _sync25.first_readings(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="MK8").current == 0.0


def test_0025_extends_the_dbt36_note_with_the_594_bytes():
    _item("DBT-36", "todo", 0)
    _sync25.sync_notes(RoadmapItem)
    note = RoadmapItem.objects.get(code="DBT-36").note
    assert "929 بايتاً" in note and "+703 بايتاً" in note and "ولم يُقَس المجموعُ" in note


def test_0025_moves_n041_to_67_as_published_but_not_visually_checked_and_never_closes_it():
    _item("N-041", "doing", 33, pr="#577")
    assert _sync25.sync(RoadmapItem) == ["N-041"]
    assert _sync25.sync(RoadmapItem) == []
    n041 = RoadmapItem.objects.get(code="N-041")
    assert (n041.status, n041.progress, n041.pr) == ("doing", 67, "#577 #584")
    note = n041.note
    # منشورٌ بقرار المالك بعد تحقّق 8033 المبكّر، وتحقّقُها النهائيّ باقٍ الأحد، ولا معاينةَ بصريّة، ولا يُغلق.
    assert (
        "منشورٌ على الإنتاج ضمن main@9acf2e1" in note
        and "869/869" in note
        and "أُلغي الـrevert" in note
    )
    assert "تحقّقُ 8033 النهائيّ يبقى صباحَ الأحد 2026-09-27" in note and "لم يُعاين بصريّاً" in note
    assert "عدُّ طلباتٍ لا جهد ولا يُغلق" in note and "#597" in note and "لم يدخل هذا النشر" in note
    assert "غيرُ منشور" not in note and "معلَّق" not in note


def test_0025_leaves_an_n041_the_developer_moved():
    _item("N-041", "done", 100)
    assert "N-041" not in _sync25.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="N-041").note == ""


def test_0025_moves_sch08_to_95_by_the_sessions_suggestion_never_to_100():
    _item("SCH-08", "doing", 90)
    assert _sync25.sync(RoadmapItem) == ["SCH-08"]
    assert _sync25.sync(RoadmapItem) == []
    sch08 = RoadmapItem.objects.get(code="SCH-08")
    assert (sch08.status, sch08.progress) == ("doing", 95)
    note = sch08.note
    # القياسُ الحقيقيّ 869/869، والثغرةُ وإصلاحُها (#596 قيد الفحوص) يُذكران، ولا 100% قبل النشر والقياس النهائيّ.
    assert "869 من 869" in note and "#596" in note and "قيد الفحوص" in note and "لا 100%" in note
    assert "2026-09-27" in note and "اقتراحُ 8033" in note and "أصلحها المالكُ بنفسه" in note


def test_0025_leaves_a_sch08_the_developer_moved():
    _item("SCH-08", "done", 100)
    assert "SCH-08" not in _sync25.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="SCH-08").note == ""


def test_0025_never_claims_a_publication_delay_reason_that_the_owner_decision_changed():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0025_sync_kpis_2026_09_25").origin
    body = open(origin, encoding="utf-8").read()
    assert not re.search("تعليق نشر|نشرُ main معلَّق|ينتظر تحقّق 8033|معلَّق النشر", body)
    assert "مدموجٌ غيرُ منشور" not in body


def test_0025_adds_a_dbt36_note_about_the_narrow_css_margin_without_moving_it():
    _item("DBT-36", "todo", 0)
    assert _sync25.sync_notes(RoadmapItem) == ["DBT-36"]
    assert _sync25.sync_notes(RoadmapItem) == []
    dbt36 = RoadmapItem.objects.get(code="DBT-36")
    assert (dbt36.status, dbt36.progress) == ("todo", 0)
    assert "929 بايتاً" in dbt36.note and "ولم يُقَس المجموعُ" in dbt36.note


def test_0025_leaves_a_rep03_the_developer_moved_or_a_rep03_still_at_todo():
    _item("REP-03", "todo", 0, gate="owner")
    assert _sync25.sync(RoadmapItem) == []
    rep03 = RoadmapItem.objects.get(code="REP-03")
    assert (rep03.status, rep03.progress, rep03.gate, rep03.note) == ("todo", 0, "owner", "")


def test_0025_adds_a_short_u03_note_without_touching_its_state_dates_or_dependencies():
    from datetime import date

    _item("U-03", "todo", 0, start_date=date(2026, 9, 21), end_date=date(2026, 9, 25), deps="U-01")
    assert _sync25.sync_notes(RoadmapItem) == ["U-03"]
    assert _sync25.sync_notes(RoadmapItem) == []
    u03 = RoadmapItem.objects.get(code="U-03")
    assert (u03.status, u03.progress, u03.deps) == ("todo", 0, "U-01")
    assert (str(u03.start_date), str(u03.end_date)) == ("2026-09-21", "2026-09-25")
    assert "لا تطابق" in u03.note and "لم يُغيَّر موعدُه ولا اعتماديّاتُه" in u03.note


def test_0025_widens_sch16_by_a_note_and_registers_no_doc_fix_debt_on_sch19():
    _item("SCH-16", "todo", 0)
    _item("SCH-19", "todo", 0)
    assert _sync25.sync_notes(RoadmapItem) == ["SCH-16"]
    assert _sync25.sync_notes(RoadmapItem) == []
    sch16 = RoadmapItem.objects.get(code="SCH-16")
    assert (sch16.status, sch16.progress) == ("todo", 0)
    assert (
        "998 من سقف 1000" in sch16.note
        and "يشمل المختبر" in sch16.note
        and "latest_baseline" in sch16.note
    )
    assert "لم يُغيَّر موعدُه ولا معيارُه" in sch16.note
    # تصحيحُ الترويسة أُصلح محلّياً عند 8033: لا دَينَ ولا ملاحظة على SCH-19.
    assert RoadmapItem.objects.get(code="SCH-19").note == ""


def test_0025_leaves_sch11_the_developer_moved():
    _item("SCH-11", "done", 100)
    assert _sync25.sync_notes(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="SCH-11").note == ""


def test_0025_forwards_does_nothing_on_an_empty_database_and_is_idempotent():
    _sync25.forwards(_Apps25, None)
    assert RoadmapKpi.objects.count() == 0
    _seed_sk25()
    _item("SCH-11", "doing", 15)
    _sync25.forwards(_Apps25, None)

    def snapshot():
        return (
            list(
                RoadmapKpi.objects.order_by("code").values_list(
                    "code", "current", "history", "source"
                )
            ),
            list(RoadmapItem.objects.values_list("code", "status", "progress", "note")),
        )

    first = snapshot()
    _sync25.forwards(_Apps25, None)
    assert snapshot() == first


def test_0025_publishes_no_personal_number_and_no_hash():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0025_sync_kpis_2026_09_25").origin
    body = open(origin, encoding="utf-8").read()
    bs = chr(92)
    assert not re.search(bs + "b" + bs + "d{11}" + bs + "b", body)
    assert not re.search(bs + "b[0-9a-f]{40}" + bs + "b", body)


def test_0025_records_the_n041_reader_measurement_after_publication_as_a_read_not_a_visual_check():
    _item("N-041", "doing", 33, pr="#577")
    _sync25.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="N-041").note
    # قياسُ القارئ بعد النشر (869 خانةً، 0/0/0 فروقاً) قراءةٌ على الإنتاج لا معاينةٌ بصريّة للصفحة.
    assert "869 خانةً كلُّها source=actual" in note and "ناقص 0 وزائد 0 واختلاف 0" in note
    assert "قياسٌ للقارئ لا معاينةٌ بصريّةٌ للصفحة" in note and "source=plan" in note


def test_0025_records_the_591_production_check_and_that_dbt45_started_unpushed():
    _item("DBT-44", "done", 100, pr="#576")
    _sync25.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="DBT-44").note
    assert "تحقّقُ 8103 على الإنتاج" in note and "لم يُدفع" in note and "DBT-45" in note


# ── 0026: RD1 وRD3 (قراراتُ المالك) ومواعيدُ U-02/U-03 وميتا الخارطة وREP-02 وREP-05 و#596 وتصحيحُ توقيتَين ──

_sync26 = importlib.import_module("roadmap.migrations.0026_sync_items_2026_09_25f")


class _Apps26:
    @staticmethod
    def get_model(_app, name):
        return {
            "RoadmapKpi": RoadmapKpi,
            "RoadmapDecision": RoadmapDecision,
            "RoadmapMeta": RoadmapMeta,
        }.get(name, RoadmapItem)


_N041_OLD = (
    "قياسُ القارئ بعد النشر (8033، قراءةٌ على الإنتاج، الجمعة 2026-09-25 نحو 11:15 الدوحة): 869 خانة"
)
_SCH08_OLD = "**95% باقتراح 8033 (2026-09-25 نحو 10:50 الدوحة، قياسٌ قرائيٌّ على الإنتاج):** جلسات"


def _meta26(**over):
    data = {
        "windows": [
            "لا نشرَ الأحد–الخميس 07:00–14:00 بتوقيت الدوحة.",
            "نافذة الجمعة 2026-09-25 (عطلة المدرسة): U-01 ثم U-03 — نسخة مرآة لا على المجلّد مباشرة، وكلّ جلسات Claude مغلقة.",
            "نطاقُ التنظيف كما في الخطّة.",
        ],
        "rules": [
            "قاعدةٌ أخرى.",
            "نافذة الجمعة 2026-09-25 محجوزة لـU-01/U-03؛ لا عمل موازٍ فيها.",
        ],
        "milestones": [
            {
                "d": "2026-09-25",
                "name": "نافذة الجمعة: U-01 ثم U-03 (تدوير المفتاح وتنظيف التاريخ) — لا جلسات Claude",
            },
            {"d": "2026-10-08", "name": "موعد U-04"},
        ],
        "criticalPath": [
            "U-02 مصير الفروع المفتوحة (قبل 09-24) لأنّ إعادة كتابة التاريخ تكسر كلّ فرعٍ مفتوح.",
            "U-01 إصلاح الأعمدة المشفَّرة.",
            "U-03 تدوير المفتاح + تنظيف التاريخ في نافذةٍ واحدة معزولة بلا جلساتٍ متوازية.",
        ],
        "phases": [
            {
                "key": "P0",
                "goal": "خطوط أساس مسجَّلة، وU-01/U-02/U-03 في نافذة الجمعة 09-25 (كلّ جلسات Claude مغلقة)",
                "start": "2026-09-21",
                "end": "2026-09-27",
            }
        ],
    }
    data.update(over)
    return RoadmapMeta.objects.create(key="roadmap", data=data)


def _seed_rd26():
    from datetime import date

    for code in ("RD1", "RD3", "RD4"):
        RoadmapDecision.objects.create(
            code=code, title=f"قرار {code}", status="open", recommendation="توصية"
        )
    _item(
        "U-02",
        "doing",
        50,
        start_date=date(2026, 9, 21),
        end_date=date(2026, 9, 24),
        deps="—",
        criterion="قرار مسجّل لكل فرع",
    )
    _item(
        "U-03",
        "todo",
        0,
        start_date=date(2026, 9, 21),
        end_date=date(2026, 9, 25),
        deps="U-01، U-02، إغلاق كل جلسات Claude وقتها",
        criterion="K7=0 وعدّاد decrypt_field الفاشل = 0 بعد التدوير",
    )


def test_0026_corrects_the_two_estimated_times_once_and_only_where_the_old_text_survives():
    _item("N-041", "doing", 67, note=f"[2026-09-25] {_N041_OLD}")
    _item("SCH-08", "doing", 95, note=f"[2026-09-25] {_SCH08_OLD}")
    assert _sync26.correct(RoadmapItem) == ["N-041", "SCH-08"]
    assert _sync26.correct(RoadmapItem) == []
    n041 = RoadmapItem.objects.get(code="N-041").note
    sch08 = RoadmapItem.objects.get(code="SCH-08").note
    assert "نحو 10:00 الدوحة" in n041 and "11:15" not in n041
    assert "(صباحَ 2026-09-25، قياسٌ قرائيٌّ على الإنتاج)" in sch08 and "10:50" not in sch08
    # باقي النصّ سليم.
    assert n041.endswith("869 خانة") and sch08.endswith("جلسات")


def test_0026_leaves_a_note_the_developer_already_rewrote_without_the_estimated_time():
    _item("N-041", "doing", 67, note="كتب المطوّر ملاحظته بنفسه")
    assert _sync26.correct(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-041").note == "كتب المطوّر ملاحظته بنفسه"


def test_0026_records_596_merged_but_unpublished_and_keeps_sch08_at_95():
    _item("SCH-08", "doing", 95, pr="#548")
    assert _sync26.sync(RoadmapItem) == ["SCH-08"]
    assert _sync26.sync(RoadmapItem) == []
    sch08 = RoadmapItem.objects.get(code="SCH-08")
    assert (sch08.status, sch08.progress, sch08.pr) == ("doing", 95, "#548 #596")
    note = sch08.note
    assert "c7e97cc3" in note and "لم يُنشر بعدُ" in note and "تبقى النسبةُ 95%" in note
    assert "2026-09-27" in note and "06:47" in note and "اقتراحُ 8033" in note


def test_0026_leaves_an_sch08_the_developer_moved():
    _item("SCH-08", "done", 100)
    assert _sync26.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="SCH-08").note == ""


def test_0026_never_overflows_the_pr_field_limit():
    crowded = " ".join(f"#{n}" for n in range(500, 513))
    assert len(crowded) == 64
    _item("SCH-08", "doing", 95, pr=crowded)
    assert _sync26.sync(RoadmapItem) == ["SCH-08"]
    sch08 = RoadmapItem.objects.get(code="SCH-08")
    # الحقلُ لا يتجاوز 64 ويبقى كما هو، والملاحظةُ تُلحق.
    assert sch08.pr == crowded and "#596 اندمج" in sch08.note


def test_0026_moves_rep02_to_doing_25_with_a_neutral_sentence_and_keeps_its_gate():
    _item("REP-02", "todo", 0, gate="owner")
    assert _sync26.sync(RoadmapItem) == ["REP-02"]
    assert _sync26.sync(RoadmapItem) == []
    rep02 = RoadmapItem.objects.get(code="REP-02")
    assert (rep02.status, rep02.progress, rep02.gate) == ("doing", 25, "owner")
    note = rep02.note
    assert "سُجّلت المراجعةُ في وحدة /breach/ (2026-09-25)" in note
    assert "التقييمُ والقرارُ عند المسؤول (RD4 مفتوح)" in note
    # النسبةُ اقتراحٌ باشتقاقٍ صريح لا قياس، وقرارُ الحالة للمالك.
    assert "خطوةٌ من أربعٍ متساوية" in note and "اقتراحُ جلسة Git لا قياس" in note
    assert "قرارُ الحالة والنسبة للمالك" in note
    for term in ("الحادثة", "قيد التقييم", "تسرّب", "تسريب"):
        assert term not in note


def test_0026_leaves_a_rep02_the_owner_or_git_session_already_moved():
    _item("REP-02", "doing", 50, gate="owner")
    assert _sync26.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-02").note == ""


def test_0026_closes_rep05_and_clears_its_gate_without_names_or_counts():
    _item("REP-05", "todo", 0, gate="owner")
    assert _sync26.sync(RoadmapItem) == ["REP-05"]
    assert _sync26.sync(RoadmapItem) == []
    rep05 = RoadmapItem.objects.get(code="REP-05")
    assert (rep05.status, rep05.progress, rep05.gate) == ("done", 100, "")
    assert "REP-05 منجز" in rep05.note and "RK2 = 0" in rep05.note and "REP-08" in rep05.note
    assert "قرارُ المالك ولا يمسّ هذا الإغلاق" in rep05.note
    assert "wave" not in rep05.note and "archive/" not in rep05.note


def test_0026_leaves_a_rep05_the_developer_moved():
    _item("REP-05", "doing", 40, gate="owner")
    assert _sync26.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-05").gate == "owner"


def test_0026_records_rk2_at_zero_keeping_the_baseline_and_appending_a_history_point():
    _kpi(
        "RK2",
        5.0,
        _sync26.DAY,
        source="مقارنةُ الفروع بـmain",
        history=[{"d": "2026-09-25", "v": 5.0}],
    )
    assert _sync26.sync_kpis(RoadmapKpi) == ["RK2"]
    assert _sync26.sync_kpis(RoadmapKpi) == []
    kpi = RoadmapKpi.objects.get(code="RK2")
    assert (kpi.current, kpi.baseline, kpi.measured_at) == (0.0, 5.0, _sync26.DAY)
    assert kpi.history == [{"d": "2026-09-25", "v": 0.0}]
    assert "بعد REP-05" in kpi.source


def test_0026_leaves_an_rk2_that_was_remeasured():
    _kpi("RK2", 2.0, _sync26.DAY)
    assert _sync26.sync_kpis(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="RK2").current == 2.0


def test_0026_adds_the_lay03_performance_budget_caution_as_a_note_only():
    _item("LAY-03", "doing", 50)
    assert _sync26.sync_notes(RoadmapItem) == ["LAY-03"]
    assert _sync26.sync_notes(RoadmapItem) == []
    lay03 = RoadmapItem.objects.get(code="LAY-03")
    assert (lay03.status, lay03.progress) == ("doing", 50)
    assert (
        "CLS 0.074" in lay03.note
        and "سقف 0.1" in lay03.note
        and "test_web_vitals_budget" in lay03.note
    )
    assert "لم تُغيَّر الحالةُ ولا التقدّمُ ولا الموعد" in lay03.note


def test_0026_decides_rd1_and_rd3_only_and_leaves_rd4_open():
    _seed_rd26()
    assert _sync26.decide(RoadmapDecision) == ["RD1", "RD3"]
    assert _sync26.decide(RoadmapDecision) == []
    for code in ("RD1", "RD3"):
        d = RoadmapDecision.objects.get(code=code)
        assert (d.status, d.decision_date) == ("decided", _sync26.DAY), code
        assert "أكّده لجلسة Git ثمّ لجلسة الخارطة مباشرةً" in d.recommendation, code
    assert "يبقى المستودعُ عامّاً حتى نافذة إعادة الكتابة" in (
        RoadmapDecision.objects.get(code="RD1").recommendation
    )
    rd3 = RoadmapDecision.objects.get(code="RD3").recommendation
    assert "الجمعة 2026-10-02" in rd3 and "10-01 بعد 14:00" in rd3 and "السبتَ 10-03" in rd3
    rd4 = RoadmapDecision.objects.get(code="RD4")
    assert (rd4.status, rd4.decision_date, rd4.recommendation) == ("open", None, "توصية")


def test_0026_keeps_a_decision_the_owner_already_took_differently():
    RoadmapDecision.objects.create(code="RD1", title="x", status="deferred", recommendation="أجّله")
    RoadmapDecision.objects.create(code="RD3", title="x", status="decided", recommendation="حسمه")
    assert _sync26.decide(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="RD1").status == "deferred"
    assert RoadmapDecision.objects.get(code="RD3").recommendation == "حسمه"


def test_0026_moves_u02_and_u03_by_rd3_without_touching_status_or_progress():
    _seed_rd26()
    assert _sync26.reschedule(RoadmapItem) == ["U-02", "U-03"]
    assert _sync26.reschedule(RoadmapItem) == []
    u02 = RoadmapItem.objects.get(code="U-02")
    assert (u02.status, u02.progress) == ("doing", 50)
    assert (str(u02.start_date), str(u02.end_date)) == ("2026-09-21", "2026-09-29")
    assert u02.deps == "REP-05" and u02.criterion == "قرار مسجّل لكل فرع"
    assert "قرارُ المالك RD3" in u02.date_basis and "2026-09-24" in u02.date_basis
    assert "يُغلق بإغلاق REP-05" in u02.note and "لم تُغيَّر حالتُه ولا تقدّمُه" in u02.note
    u03 = RoadmapItem.objects.get(code="U-03")
    assert (u03.status, u03.progress) == ("todo", 0)
    assert (str(u03.start_date), str(u03.end_date)) == ("2026-10-01", "2026-10-03")
    assert u03.deps == (
        "U-01، U-02، إغلاق كل جلسات Claude وقتها، REP-01، REP-03، REP-06، REP-07، REP-08، RD1، RD3، RD7"
    )
    assert u03.criterion == (
        "K7=0 وعدّاد decrypt_field الفاشل = 0 بعد التدوير؛ التحقّقُ يفتح الأرشيفات (RK4 = 0)"
    )
    assert "الجمعةَ 2026-10-02" in u03.note and "الخميسَ 10-01 بعد 14:00" in u03.note


def test_0026_does_not_duplicate_dependencies_already_present():
    _seed_rd26()
    u03 = RoadmapItem.objects.get(code="U-03")
    u03.deps = "U-01، REP-01، RD3"
    u03.save()
    _sync26.reschedule(RoadmapItem)
    deps = RoadmapItem.objects.get(code="U-03").deps
    assert deps.count("REP-01") == 1 and deps.count("RD3") == 1
    assert deps.startswith("U-01، REP-01، RD3، REP-03")


def test_0026_leaves_a_u03_or_u02_the_developer_moved():
    from datetime import date

    _seed_rd26()
    u03 = RoadmapItem.objects.get(code="U-03")
    u03.end_date = date(2026, 10, 9)
    u03.save()
    RoadmapItem.objects.filter(code="U-02").update(progress=70)
    assert _sync26.reschedule(RoadmapItem) == []
    assert str(RoadmapItem.objects.get(code="U-03").end_date) == "2026-10-09"
    assert RoadmapItem.objects.get(code="U-02").note == ""


def test_0026_edits_only_the_window_text_milestone_and_critical_path_in_the_meta():
    _meta26()
    assert sorted(_sync26.edit_meta(RoadmapMeta)) == [
        "criticalPath",
        "milestones",
        "rules",
        "windows",
    ]
    assert _sync26.edit_meta(RoadmapMeta) == []
    data = RoadmapMeta.objects.get(key="roadmap").data
    assert data["windows"][1].startswith(
        "نافذة الجمعة 2026-10-02 (عطلة المدرسة؛ تبدأ الخميس 10-01 بعد 14:00"
    )
    assert "U-03 بعد U-01 — نسخة مرآة" in data["windows"][1]
    assert data["windows"][0] == "لا نشرَ الأحد–الخميس 07:00–14:00 بتوقيت الدوحة."
    assert data["windows"][2] == "نطاقُ التنظيف كما في الخطّة."
    assert data["rules"][0] == "قاعدةٌ أخرى."
    assert data["rules"][1].startswith("نافذة U-03 الجمعة 2026-10-02") and "RD3" in data["rules"][1]
    assert data["milestones"][0]["d"] == "2026-10-02"
    assert data["milestones"][0]["name"].startswith("نافذة الجمعة: U-03 بعد U-01 (تدوير المفتاح")
    assert data["milestones"][0]["name"].endswith("— قرارُ المالك RD3 2026-09-25")
    assert data["milestones"][1] == {"d": "2026-10-08", "name": "موعد U-04"}
    assert "(قبل 09-29)" in data["criticalPath"][0] and "(قبل 09-24)" not in data["criticalPath"][0]
    assert data["criticalPath"][1] == "U-01 إصلاح الأعمدة المشفَّرة."
    assert data["criticalPath"][2].endswith(
        "نافذتُه الجمعة 2026-10-02 (قرارُ المالك RD3 2026-09-25)."
    )


def test_0026_leaves_the_phase_goal_and_the_u01_wording_untouched():
    _meta26()
    _sync26.edit_meta(RoadmapMeta)
    data = RoadmapMeta.objects.get(key="roadmap").data
    # وصفُ هدف المرحلة P0 بنيةُ المالك؛ يُبلَّغ تناقضُه مع RD3 ولا يُعدَّل هنا.
    assert data["phases"][0]["goal"].endswith("في نافذة الجمعة 09-25 (كلّ جلسات Claude مغلقة)")
    assert data["phases"][0]["end"] == "2026-09-27"
    assert data["criticalPath"][1].startswith("U-01 ")


def test_0026_leaves_a_meta_the_owner_already_edited_and_tolerates_a_missing_or_odd_meta():
    assert _sync26.edit_meta(RoadmapMeta) == []
    _meta26(
        windows=["نافذةٌ حرّرها المالك"],
        rules=["قاعدةٌ حرّرها المالك"],
        milestones=[{"d": "2026-10-02", "name": "حرّره المالك"}],
        criticalPath=["U-03 تدوير المفتاح، نافذتُه الجمعة 2026-10-02 (بتحرير المالك)"],
    )
    before = RoadmapMeta.objects.get(key="roadmap").data
    assert _sync26.edit_meta(RoadmapMeta) == []
    assert RoadmapMeta.objects.get(key="roadmap").data == before
    RoadmapMeta.objects.filter(key="roadmap").update(
        data={"windows": "ليست قائمة", "milestones": 3}
    )
    assert _sync26.edit_meta(RoadmapMeta) == []


def test_0026_forwards_does_nothing_on_an_empty_database_and_is_idempotent():
    _sync26.forwards(_Apps26, None)
    assert RoadmapMeta.objects.count() == 0 and RoadmapDecision.objects.count() == 0
    _seed_rd26()
    _meta26()
    _kpi("RK2", 5.0, _sync26.DAY)
    _item("SCH-08", "doing", 95, pr="#548", note=f"[2026-09-25] {_SCH08_OLD}")
    _item("N-041", "doing", 67, note=f"[2026-09-25] {_N041_OLD}")
    for code, status, progress in (
        ("REP-02", "todo", 0),
        ("REP-05", "todo", 0),
        ("LAY-03", "doing", 50),
    ):
        _item(code, status, progress)
    _sync26.forwards(_Apps26, None)

    def snapshot():
        return (
            list(
                RoadmapItem.objects.order_by("code").values_list(
                    "code", "status", "progress", "deps", "note"
                )
            ),
            list(
                RoadmapDecision.objects.order_by("code").values_list(
                    "code", "status", "recommendation"
                )
            ),
            list(RoadmapKpi.objects.values_list("code", "current", "history", "source")),
            RoadmapMeta.objects.get(key="roadmap").data,
        )

    first = snapshot()
    _sync26.forwards(_Apps26, None)
    assert snapshot() == first


def test_0026_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0026_sync_items_2026_09_25f").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "غيرُ صفر",
        "كم شخصاً",
        "التاريخ العامّ",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمةٌ افتراضيّةٌ",
        "رقمٌ حقيقيّ",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)
    assert "تعليق نشر" not in body and "معلَّق النشر" not in body and "نشرُ main معلَّق" not in body


# ── 0027: ما نُشر بـmain@f42633b وما اندمج بعده (#586 و#597 و#601)، وتقدّمُ REP-06، وتصحيحُ «غيرُ منشور» ──

_sync27 = importlib.import_module("roadmap.migrations.0027_sync_items_2026_09_25g")


class _Apps27:
    @staticmethod
    def get_model(_app, name):
        return RoadmapKpi if name == "RoadmapKpi" else RoadmapItem


def test_0027_corrects_the_sch08_note_written_by_0026_to_published_and_keeps_it_at_95():
    _item("SCH-08", "doing", 95, pr="#548")
    assert _sync26.sync(RoadmapItem) == ["SCH-08"]
    assert "لم يُنشر بعدُ" in RoadmapItem.objects.get(code="SCH-08").note
    assert _sync27.correct(RoadmapItem) == ["SCH-08"]
    assert _sync27.correct(RoadmapItem) == []
    sch08 = RoadmapItem.objects.get(code="SCH-08")
    note = sch08.note
    assert (sch08.status, sch08.progress) == ("doing", 95)
    assert "منشورٌ على الإنتاج ضمن main@f42633b" in note and "869 من 869" in note
    assert "لم يُنشر بعدُ" not in note and "حتى يُنشر ويُقاس" not in note
    assert "حتى يُقاس نهائيّاً صباحَ الأحد 2026-09-27" in note and "تبقى النسبةُ 95%" in note


def test_0027_corrects_the_lay03_and_dbt36_phrases_written_by_0025():
    _item("LAY-03", "doing", 50, pr="#567 #585")
    _item("DBT-36", "todo", 0)
    assert _sync25.sync(RoadmapItem) == ["LAY-03"]
    assert _sync25.sync_notes(RoadmapItem) == ["DBT-36"]
    lay03_before = RoadmapItem.objects.get(code="LAY-03").note
    assert "غيرُ منشورٍ بعدُ" in lay03_before and "#586 قيد الطابور" in lay03_before
    assert _sync27.correct(RoadmapItem) == ["LAY-03", "DBT-36"]
    assert _sync27.correct(RoadmapItem) == []
    lay03 = RoadmapItem.objects.get(code="LAY-03").note
    assert "#587 مدموجٌ (b46534f6، 2026-09-25 06:57Z) ومنشورٌ ضمن main@f42633b:" in lay03
    assert "و#586 مدموجٌ (868e5f85، 07:43Z) ومنشورٌ ضمن main@f42633b:" in lay03
    assert "قيد الطابور" not in lay03 and "غيرُ منشورٍ بعدُ" not in lay03
    dbt36 = RoadmapItem.objects.get(code="DBT-36").note
    assert "(#586 و#587 مدموجان)" in dbt36 and "#586 قيد الطابور" not in dbt36


def test_0027_corrects_the_n041_and_own23_phrases_written_by_0025():
    _item("N-041", "doing", 33, pr="#577")
    _item("OWN-23", "todo", 0, gate="owner")
    assert sorted(_sync25.sync(RoadmapItem)) == ["N-041", "OWN-23"]
    assert "ولم يدخل هذا النشر" in RoadmapItem.objects.get(code="N-041").note
    assert "ولم تُدفع بانتظار إذنٍ صريح" in RoadmapItem.objects.get(code="OWN-23").note
    assert _sync27.correct(RoadmapItem) == ["N-041", "OWN-23"]
    assert _sync27.correct(RoadmapItem) == []
    n041 = RoadmapItem.objects.get(code="N-041").note
    assert "صار مدموجاً (f42633bf) ومنشوراً ضمن main@f42633b" in n041
    assert "ولم يدخل هذا النشر" not in n041 and "مفتوحٌ بدمجٍ مفعَّلٍ" not in n041
    own23 = RoadmapItem.objects.get(code="OWN-23").note
    assert "بُنيت واندمجت في #601 ونُشرت ضمن main@e7c461d" in own23
    assert "ولم تُدفع بانتظار إذنٍ صريح" not in own23


def test_0027_corrects_the_dbt44_phrase_about_dbt45_being_on_an_unpushed_branch():
    _item("DBT-44", "done", 100, pr="#576")
    assert _sync25.sync(RoadmapItem) == ["DBT-44"]
    assert "بدأته 8103 على فرعٍ محلّيّ لم يُدفع" in RoadmapItem.objects.get(code="DBT-44").note
    assert _sync27.correct(RoadmapItem) == ["DBT-44"]
    assert _sync27.correct(RoadmapItem) == []
    note = RoadmapItem.objects.get(code="DBT-44").note
    assert "صار #600 مدموجاً وسطحُ المكتب 0 من 491" in note and "لم يُدفع" not in note


def test_0027_closes_dbt45_by_600_published_with_the_ci_baseline():
    _item("DBT-45", "todo", 0)
    assert _sync27.sync(RoadmapItem) == ["DBT-45"]
    assert _sync27.sync(RoadmapItem) == []
    dbt45 = RoadmapItem.objects.get(code="DBT-45")
    assert (dbt45.status, dbt45.progress, dbt45.pr) == ("done", 100, "#600")
    note = dbt45.note
    # نُشر #600 في main@ff70a32 بتحقّق 8103 على الإنتاج (القاعدةُ العامّةُ للخانات في CSS المبصوم).
    assert "ea95a261" in note and "منشورٌ على الإنتاج ضمن main@ff70a32" in note
    assert "تحقّقُ 8103 على الإنتاج" in note and "خارجَ كتلة coarse" in note
    assert "غيرُ منشور" not in note and "بعد نشره" not in note
    assert (
        "0 من 491" in note and "0 من 431 (Chromium) و0 من 434 (WebKit)" in note and "K2 = 0" in note
    )
    assert "قياسٌ لا إعفاء" in note and "23 من 23" in note
    assert "صافي −282 بايتاً" in note


def test_0027_leaves_a_dbt45_the_developer_moved():
    _item("DBT-45", "doing", 60)
    assert _sync27.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="DBT-45").note == ""


def test_0027_records_mk1_at_zero_and_mk2_kept_at_zero_keeping_history():
    _kpi(
        "MK1",
        0.2,
        _sync25.PREVIOUS,
        source="خطّة الجوال K1",
        history=[{"d": "2026-09-24", "v": 0.2}],
    )
    _kpi(
        "MK2",
        0.0,
        _sync25.PREVIOUS,
        source="خطّة الجوال K2",
        history=[{"d": "2026-09-24", "v": 0.0}],
    )
    assert _sync27.sync_kpis(RoadmapKpi) == ["MK1", "MK2"]
    assert _sync27.sync_kpis(RoadmapKpi) == []
    mk1 = RoadmapKpi.objects.get(code="MK1")
    assert (mk1.current, mk1.measured_at) == (0.0, _sync27.DAY)
    assert mk1.history == [{"d": "2026-09-24", "v": 0.2}, {"d": "2026-09-25", "v": 0.0}]
    assert "Chromium 0 من 431 وWebKit 0 من 434" in mk1.source
    assert RoadmapKpi.objects.get(code="MK2").current == 0.0


def test_0027_leaves_an_mk1_that_was_remeasured():
    _kpi("MK1", 0.1, _sync25.PREVIOUS)
    assert _sync27.sync_kpis(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="MK1").current == 0.1


def test_0027_leaves_a_note_the_developer_already_rewrote():
    _item("SCH-08", "doing", 95, note="كتب المطوّر ملاحظته بنفسه")
    _item("LAY-03", "doing", 50, note="ملاحظةٌ أخرى")
    assert _sync27.correct(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="SCH-08").note == "كتب المطوّر ملاحظته بنفسه"
    assert RoadmapItem.objects.get(code="LAY-03").note == "ملاحظةٌ أخرى"


def test_0027_closes_n041_at_3_of_3_with_the_three_reservations_and_keeps_d21_open():
    _item("N-041", "doing", 67, pr="#577 #584")
    assert _sync27.sync(RoadmapItem) == ["N-041"]
    assert _sync27.sync(RoadmapItem) == []
    n041 = RoadmapItem.objects.get(code="N-041")
    assert (n041.status, n041.progress, n041.pr) == ("done", 100, "#577 #584 #597")
    note = n041.note
    assert "منشورٌ على الإنتاج ضمن main@f42633b" in note and "N-041 → منجز 3/3" in note
    assert "(1) لم تُعاين الورقةُ وPDF وExcel بصرياً على الإنتاج" in note
    # قياسُ 8061 اللاحقُ محلّيٌّ لا على الإنتاج، فيُسقط تحفّظَ تقسيم صفحات PDF ويُبقي معاينةَ الإنتاج عند المالك.
    assert "(2) صفحاتُ «جدول لكلّ معلّم/شعبة» تبقى على الخطّة عمداً" in note
    assert "على قاعدة جلستها المحلّيّة لا الإنتاج" in note and "8751 حصّة أيّام" in note
    assert "صفحةٌ واحدة كالخطّة" in note and "شريطٍ 13.6mm بلا قصّ" in note
    assert "A1:AL81 للعامّ، A1:J11 للمعلّم" in note and "مقيسٌ محلّياً: صفحةٌ واحدة" in note
    assert "ويبقى (1) معاينةُ الإنتاج نفسِه بصرياً عند المالك" in note
    assert "لم يُقَس تقسيمُ صفحات PDF" not in note
    assert "عدُّ طلباتٍ (3 من 3) لا جهد" in note and "D-21 ما زال مفتوحاً" in note
    assert "12 اختباراً جديداً" in note and "سقطت الأربعةُ قبل إصلاحين" in note


def test_0027_leaves_an_n041_the_developer_moved():
    _item("N-041", "doing", 90)
    assert _sync27.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-041").note == ""


def test_0027_moves_own23_to_60_by_8096s_suggestion_keeping_its_gate_and_recording_it_published():
    _item("OWN-23", "doing", 30, pr="#593", gate="owner")
    assert _sync27.sync(RoadmapItem) == ["OWN-23"]
    assert _sync27.sync(RoadmapItem) == []
    own23 = RoadmapItem.objects.get(code="OWN-23")
    assert (own23.status, own23.progress, own23.pr, own23.gate) == (
        "doing",
        60,
        "#593 #601",
        "owner",
    )
    note = own23.note
    assert "core.refresh_backup_status" in note and "أخضرُ ≤ 30 ساعة" in note
    # نُشر #601 في main@e7c461d بإخطارٍ ثانٍ من جلسة النشر؛ والمعاينةُ المرسومةُ لـ/admin/ عند المالك فلا «تحقّق مرسوم».
    assert "منشورٌ على الإنتاج ضمن main@e7c461d" in note and "مهامُّ Celery 29 (كانت 28)" in note
    assert "لم يُعاين /admin/ مرسوماً على الإنتاج" in note and "فلا يُسجَّل «تحقّق مرسوم»" in note
    assert "غيرُ منشورٍ" not in note
    # النسبةُ اقتراحٌ باشتقاقٍ صريح لا قياس، والتنبيهُ عند الأحمر باقٍ فالبندُ مفتوح.
    assert "اقتراحُ 8096" in note and "لا قياس" in note and "فالبندُ مفتوح" in note
    assert "الحالةُ القديمةُ (> 3 ساعات) تُوسَم ولا تُطمئن" in note


def test_0027_leaves_an_own23_the_developer_moved():
    _item("OWN-23", "doing", 45, gate="owner")
    assert _sync27.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="OWN-23").note == ""


def test_0027_records_lay03_586_with_the_measurement_and_leaves_state_dates_untouched():
    from datetime import date

    _item(
        "LAY-03",
        "doing",
        50,
        pr="#567 #585",
        start_date=date(2026, 10, 19),
        end_date=date(2026, 11, 6),
    )
    assert _sync27.sync(RoadmapItem) == ["LAY-03"]
    assert _sync27.sync(RoadmapItem) == []
    lay03 = RoadmapItem.objects.get(code="LAY-03")
    assert (lay03.status, lay03.progress, lay03.pr) == ("doing", 50, "#567 #585 #586")
    assert (str(lay03.start_date), str(lay03.end_date)) == ("2026-10-19", "2026-11-06")
    note = lay03.note
    assert "164 صفحةً × 6 عروض" in note and "984 خليّة" in note and "405px ← 0" in note
    assert "تكتمل ثلاثيّةُ إصلاحات ADR-0006 (#585 و#586 و#587)" in note and "LAY-08" in note


def test_0027_closes_rep06_at_5_of_5_and_never_records_rk4_at_zero():
    _kpi("RK4", 12.0, _sync26.DAY)
    _item("REP-06", "todo", 0)
    assert _sync27.sync(RoadmapItem) == ["REP-06"]
    assert _sync27.sync(RoadmapItem) == []
    rep06 = RoadmapItem.objects.get(code="REP-06")
    assert (rep06.status, rep06.progress) == ("done", 100)
    note = rep06.note
    assert "بروفةُ إعادة الكتابة على مرآة ناجحة (RK4 = 0 على الناتج)" in note
    assert "5 من 5 خطواتٍ متساوية" in note and "إفادةُ جلسة Git" in note
    assert "الصفرُ للبروفة وحدها" in note and "لا يُسجَّل RK4 = 0 في المؤشّر قبل نافذة 10-02" in note
    # المؤشّرُ نفسُه لا يُمسّ، ولا وصفَ لحالة المستودع العامّ.
    assert RoadmapKpi.objects.get(code="RK4").current == 12.0
    assert "غيرُ صفر" not in note and "المستودع العامّ" not in note


def test_0027_moves_rep07_to_60_with_a_derivation_and_defers_rk5_to_the_merge():
    _item("REP-07", "todo", 0)
    assert _sync27.sync(RoadmapItem) == ["REP-07"]
    assert _sync27.sync(RoadmapItem) == []
    rep07 = RoadmapItem.objects.get(code="REP-07")
    assert (rep07.status, rep07.progress) == ("doing", 60)
    note = rep07.note
    assert "3 من 5 خطواتٍ متساوية" in note and "اقتراحُ جلسة Git لا قياس" in note
    assert "RK5 = 0 يُسجَّل عند اندماج الطلب لا قبله" in note
    for term in ("يسقط على main", "scripts/", ".py", "قيمة حقيقيّة"):
        assert term not in note


def test_0027_leaves_a_rep06_or_rep07_the_git_session_already_moved():
    _item("REP-06", "doing", 90)
    _item("REP-07", "done", 100)
    assert _sync27.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-06").note == ""
    assert RoadmapItem.objects.get(code="REP-07").note == ""


def test_0027_adds_the_dbt36_margin_note_without_moving_it():
    _item("DBT-36", "todo", 0)
    assert _sync27.sync_notes(RoadmapItem) == ["DBT-36"]
    assert _sync27.sync_notes(RoadmapItem) == []
    dbt36 = RoadmapItem.objects.get(code="DBT-36")
    assert (dbt36.status, dbt36.progress) == ("todo", 0)
    assert "481,649 بايتاً من سقف 481,791" in dbt36.note and "هامشٌ 142 بايتاً فقط" in dbt36.note
    assert "129 بايتاً" in dbt36.note and "لم تُغيَّر الحالةُ ولا الموعد" in dbt36.note
    # بعد #600 (8103): 481,778 ← 481,496 والهامشُ 295 بعد أن كان 13.
    assert "481,778 ← 481,496" in dbt36.note and "صافي −282 بايتاً" in dbt36.note
    assert "الهامشُ الآن **295 بايتاً**" in dbt36.note


def test_0027_never_overflows_the_pr_field_limit():
    crowded = " ".join(f"#{n}" for n in range(500, 513))
    _item("OWN-23", "doing", 30, pr=crowded, gate="owner")
    assert _sync27.sync(RoadmapItem) == ["OWN-23"]
    own23 = RoadmapItem.objects.get(code="OWN-23")
    assert own23.pr == crowded and own23.progress == 60


def test_0027_forwards_does_nothing_on_an_empty_database_and_is_idempotent():
    _sync27.forwards(_Apps27, None)
    assert RoadmapItem.objects.count() == 0
    _item("SCH-08", "doing", 95, pr="#548")
    _sync26.sync(RoadmapItem)
    _item("LAY-03", "doing", 50)
    _item("DBT-36", "todo", 0)
    _sync25.sync(RoadmapItem)
    _sync25.sync_notes(RoadmapItem)
    _item("N-041", "doing", 67, pr="#577 #584")
    _item("OWN-23", "doing", 30, pr="#593", gate="owner")
    _item("REP-06", "todo", 0)
    _sync27.forwards(_Apps27, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync27.forwards(_Apps27, None)
    assert snapshot() == first


def test_0027_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0027_sync_items_2026_09_25g").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "غيرُ صفر",
        "كم شخصاً",
        "التاريخ العامّ",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمةٌ افتراضيّةٌ",
        "رقمٌ حقيقيّ",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)
    assert "تعليق نشر" not in body and "معلَّق النشر" not in body and "نشرُ main معلَّق" not in body


# ── 0028: قراراتُ المالك المؤكَّدة مباشرةً (2026-09-25) وما يترتّب عليها ──

_sync28 = importlib.import_module("roadmap.migrations.0028_owner_decisions_2026_09_25b")


class _Apps28:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapKpi": RoadmapKpi, "RoadmapDecision": RoadmapDecision}.get(name, RoadmapItem)


def _seed_decisions28(only=None):
    for code, expected, _status, _due, _line in _sync28.DECISIONS:
        if only is None or code in only:
            RoadmapDecision.objects.create(
                code=code,
                title=f"قرار {code}",
                status=expected,
                due="مفتوح",
                recommendation="توصية",
            )


def test_0028_decides_the_confirmed_decisions_and_only_notes_the_rest():
    _seed_decisions28()
    changed = _sync28.decide(RoadmapDecision)
    assert changed == [code for code, *_ in _sync28.DECISIONS]
    assert _sync28.decide(RoadmapDecision) == []
    for code, expected, status, due, line in _sync28.DECISIONS:
        d = RoadmapDecision.objects.get(code=code)
        assert d.status == status, code
        assert line in d.recommendation and d.recommendation.startswith("توصية"), code
        # الحسمُ/التأجيلُ يكتب تاريخَه؛ والملاحظةُ وحدَها (RD4 وD-06 وMD10 وMD13) لا تكتبه.
        assert (d.decision_date == _sync28.DAY) == (status != expected), code
        if due:
            assert d.due == due, code


def test_0028_decides_exactly_the_decisions_the_owner_confirmed_and_defers_the_three_he_postponed():
    by_code = {code: status for code, _e, status, _d, _l in _sync28.DECISIONS}
    assert sorted(c for c, s in by_code.items() if s == "decided") == sorted(
        [
            "RD5",
            "RD7",
            "RD8",
            "D-01",
            "D-02",
            "D-03",
            "D-04",
            "D-05",
            "D-07",
            "D-14",
            "D-15",
            "D-23",
            "D-24",
            "MD2",
            "MD3",
            "MD4",
            "MD13",
        ]
    )
    assert sorted(c for c, s in by_code.items() if s == "deferred") == ["D-09", "MD5", "RD6"]
    # ما لم يؤكّده المالك أو أبقاه مفتوحاً لا يُحسم.
    for code in ("RD4", "D-06", "MD10"):
        assert by_code[code] == "open", code
    for code in ("D-08", "D-21", "D-22", "OWN-03"):
        assert code not in by_code


def test_0028_keeps_rd4_open_with_the_saturday_date_and_states_the_decision_is_still_the_owners():
    _seed_decisions28({"RD4"})
    _sync28.decide(RoadmapDecision)
    rd4 = RoadmapDecision.objects.get(code="RD4")
    assert (rd4.status, rd4.decision_date, rd4.due) == ("open", None, "2026-09-26")
    assert "الموعدُ لا القرار" in rd4.recommendation and "ويبقى مفتوحاً" in rd4.recommendation


def test_0028_states_that_rd5_replaces_the_original_option_and_counts_no_branches():
    import re

    _seed_decisions28({"RD5"})
    _sync28.decide(RoadmapDecision)
    rec = RoadmapDecision.objects.get(code="RD5").recommendation
    assert "خلال 48 ساعةً حدّاً أقصى" in rec and "يحلّ محلَّ الخيار (أ) بنصّه الأصليّ" in rec
    assert "سقفُ 40 وسبعةُ أيّامٍ بعد الدمج" in rec and "RK1 يستثني الفرعَ الحيَّ" in rec
    # لا عددَ فروعٍ (المستودعُ عامّ): الرقمُ الوحيدُ سقفُ السياسة 40 وساعاتُ المهلة 48.
    assert set(re.findall(r"\d+", rec)) == {"2026", "09", "25", "48", "40", "1", "08"}


def test_0028_leaves_a_decision_the_owner_already_took_differently():
    RoadmapDecision.objects.create(code="RD7", title="x", status="decided", recommendation="حسمه")
    RoadmapDecision.objects.create(code="D-09", title="x", status="decided", recommendation="حسمه")
    assert _sync28.decide(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="RD7").recommendation == "حسمه"


def test_0028_moves_d07_from_deferred_to_decided_inside_the_own06_decision_without_describing_passwords():
    _seed_decisions28({"D-07"})
    _sync28.decide(RoadmapDecision)
    d07 = RoadmapDecision.objects.get(code="D-07")
    assert (d07.status, d07.decision_date) == ("decided", _sync28.DAY)
    assert "دُمج في قرار OWN-06 (أ)" in d07.recommendation and "المستودع الخاصّ" in d07.recommendation


def test_0028_creates_d25_open_for_the_cpsat_measurement_on_oct_5_and_never_overwrites():
    assert _sync28.add_decisions(RoadmapDecision) == ["D-25"]
    assert _sync28.add_decisions(RoadmapDecision) == []
    d25 = RoadmapDecision.objects.get(code="D-25")
    assert (d25.status, d25.due, d25.blocks, d25.decider) == (
        "open",
        "2026-10-05",
        "SCH-13",
        "المالك",
    )
    assert "SK1 = 0" in d25.options and "SK4 ≤ 15%" in d25.options
    assert d25.sort_order == 139
    RoadmapDecision.objects.filter(code="D-25").update(status="decided")
    assert _sync28.add_decisions(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="D-25").status == "decided"


def test_0028_adds_each_item_note_once_without_touching_state_dates_or_gates():
    from datetime import date

    codes = []
    for code, _line in _sync28.ITEM_NOTES:
        if code not in codes:
            codes.append(code)
            _item(
                code,
                "doing",
                40,
                start_date=date(2026, 10, 1),
                end_date=date(2026, 10, 9),
                gate="owner",
            )
    assert _sync28.sync_notes(RoadmapItem) == [code for code, _l in _sync28.ITEM_NOTES]
    assert _sync28.sync_notes(RoadmapItem) == []
    for item in RoadmapItem.objects.all():
        assert (item.status, item.progress, item.gate) == ("doing", 40, "owner"), item.code
        assert (str(item.start_date), str(item.end_date)) == ("2026-10-01", "2026-10-09")
        assert "[2026-09-25]" in item.note


def test_0028_skips_a_note_for_an_absent_item():
    assert _sync28.sync_notes(RoadmapItem) == []
    assert RoadmapItem.objects.count() == 0


def test_0028_clears_only_the_owner_gate_of_the_decided_items():
    for code in _sync28.GATE_CLEARS:
        _item(code, "todo", 0, gate="owner")
    _item("U-01", "todo", 0, gate="owner")  # قرارٌ لم يرفع بوّابتَه (تشغيلٌ بيد المالك)
    _item("X-1", "todo", 0, gate="")
    RoadmapItem.objects.filter(code="M-12").update(gate="release")
    changed = _sync28.clear_gates(RoadmapItem)
    assert changed == [code for code in _sync28.GATE_CLEARS if code != "M-12"]
    assert _sync28.clear_gates(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="M-12").gate == "release"
    assert RoadmapItem.objects.get(code="U-01").gate == "owner"
    assert RoadmapItem.objects.get(code="VI-19").gate == ""


def test_0028_moves_u01_owns25_and_prp01_by_the_owners_decision():
    from datetime import date

    for code, (status, progress, start, end), *_rest in _sync28.DATES:
        _item(code, status, progress, start_date=start, end_date=end, gate="owner")
    assert _sync28.move_dates(RoadmapItem) == ["U-01", "OWN-25", "PRP-01"]
    assert _sync28.move_dates(RoadmapItem) == []
    u01 = RoadmapItem.objects.get(code="U-01")
    assert (str(u01.start_date), str(u01.end_date)) == ("2026-09-28", "2026-09-28")
    assert "الاثنين 2026-09-28 مساءً بعد الدوام" in u01.note and "كان 2026-09-25" in u01.date_basis
    assert "نسخةٍ احتياطيّةٍ حديثةٍ متحقَّقةٍ" in u01.note
    own25 = RoadmapItem.objects.get(code="OWN-25")
    assert (str(own25.start_date), str(own25.end_date)) == ("2026-09-26", "2026-09-26")
    assert "السبتَ 2026-09-26" in own25.note and "اقتراحٌ لم يؤكّده المالك" in own25.note
    prp01 = RoadmapItem.objects.get(code="PRP-01")
    assert prp01.end_date == date(2027, 5, 15) and "قبل منتصف مايو 2027" in prp01.date_basis
    # الحالةُ والتقدّمُ والبوّابةُ لا تُمسّ.
    assert all(
        (i.status, i.progress, i.gate) == ("todo", 0, "owner") for i in RoadmapItem.objects.all()
    )


def test_0028_leaves_a_date_the_developer_already_moved():
    from datetime import date

    _item("U-01", "todo", 0, start_date=date(2026, 9, 21), end_date=date(2026, 9, 27))
    _item("OWN-25", "doing", 20, start_date=date(2026, 9, 22), end_date=date(2026, 9, 29))
    assert _sync28.move_dates(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="U-01").note == ""
    assert str(RoadmapItem.objects.get(code="U-01").end_date) == "2026-09-27"


def test_0028_defers_m17_and_prp06_and_blocks_dbt34_only_from_their_expected_states():
    for code, (status, progress), *_rest in _sync28.STATUSES:
        _item(code, status, progress)
    assert _sync28.set_statuses(RoadmapItem) == ["M-17", "PRP-06", "DBT-34"]
    assert _sync28.set_statuses(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="M-17").status == "deferred"
    assert RoadmapItem.objects.get(code="PRP-06").status == "deferred"
    assert RoadmapItem.objects.get(code="DBT-34").status == "blocked"
    assert "مؤجَّلٌ بقرار** لا محجوب" in RoadmapItem.objects.get(code="M-17").note


def test_0028_leaves_a_status_the_developer_moved():
    _item("M-17", "doing", 30)
    _item("DBT-34", "done", 100)
    assert _sync28.set_statuses(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="M-17").status == "doing"


def test_0028_appends_the_definition_notes_to_rk1_and_rk7_within_the_field_limit():
    _kpi("RK1", 287.0, _sync28.DAY, source="git for-each-ref refs/heads")
    _kpi("RK7", 6.0, _sync28.DAY, source="deployments مقابل deploy_window")
    assert _sync28.kpi_source_notes(RoadmapKpi) == ["RK1", "RK7"]
    assert _sync28.kpi_source_notes(RoadmapKpi) == []
    assert "يستثني الفرعَ الحيَّ والمفتوحَ بطلب" in RoadmapKpi.objects.get(code="RK1").source
    assert "لا يُعدّ مخالفةً" in RoadmapKpi.objects.get(code="RK7").source
    # المؤشّرُ نفسُه لا يُمسّ قيمةً ولا تاريخاً.
    assert RoadmapKpi.objects.get(code="RK7").current == 6.0


def test_0028_skips_a_kpi_whose_source_would_exceed_255_characters():
    _kpi("RK1", 287.0, _sync28.DAY, source="س" * 250)
    assert _sync28.kpi_source_notes(RoadmapKpi) == []
    assert len(RoadmapKpi.objects.get(code="RK1").source) == 250


def test_0028_writes_the_owner05_exception_without_any_reason_and_the_own06_note_without_passwords():
    notes = dict(_sync28.ITEM_NOTES)
    assert "استثناءٌ موثَّقٌ للدورين من استمارة التقييم (لا يداوم شاغلُهما)" in notes["OWN-05"]
    assert "التفصيلُ في المستودع الخاصّ" in notes["OWN-06"]
    for term in ("كلمة", "مرض", "صحّة", "حمل"):
        assert term not in notes["OWN-05"] and term not in notes["OWN-06"], term


def test_0028_forwards_does_nothing_on_an_empty_database_and_is_idempotent():
    _sync28.forwards(_Apps28, None)
    assert RoadmapDecision.objects.count() == 0 and RoadmapItem.objects.count() == 0
    _seed_decisions28()
    _item(
        "U-01",
        "todo",
        0,
        start_date=_sync28.D(2026, 9, 21),
        end_date=_sync28.D(2026, 9, 25),
        gate="owner",
    )
    for code, (status, progress, start, end), *_rest in _sync28.DATES[1:]:
        _item(code, status, progress, start_date=start, end_date=end)
    for code, (status, progress), *_rest in _sync28.STATUSES:
        _item(code, status, progress)
    for code in ("VI-19", "M-12", "REP-08", "U-03", "OWN-05"):
        _item(code, "todo", 0, gate="owner")
    _kpi("RK1", 287.0, _sync28.DAY, source="س")
    _sync28.forwards(_Apps28, None)

    def snapshot():
        return (
            list(
                RoadmapDecision.objects.order_by("code").values_list(
                    "code", "status", "due", "recommendation"
                )
            ),
            list(
                RoadmapItem.objects.order_by("code").values_list(
                    "code", "status", "gate", "note", "start_date"
                )
            ),
            list(RoadmapKpi.objects.values_list("code", "source")),
        )

    first = snapshot()
    _sync28.forwards(_Apps28, None)
    assert snapshot() == first


def test_0028_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0028_owner_decisions_2026_09_25b").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)
    assert "تعليق نشر" not in body and "معلَّق النشر" not in body and "نشرُ main معلَّق" not in body


# ── 0029: #599 وVI-11 وVI-31، #602 وM-06، #606، وإعادةُ تعريف OWN-30، وبندا الجوال، وملاحظاتُ مالكي المسارات ──

_sync29 = importlib.import_module("roadmap.migrations.0029_sync_items_2026_09_25h")


class _Apps29:
    @staticmethod
    def get_model(_app, name):
        return RoadmapItem


def test_0029_closes_vi11_vi31_m06_vi23_and_moves_dbt13_only_from_their_expected_states():
    _item("VI-11", "doing", 50, pr="#583")
    _item("VI-31", "todo", 0)
    _item("M-06", "todo", 0)
    _item("VI-23", "todo", 0)
    _item("DBT-13", "blocked", 0)
    assert _sync29.sync(RoadmapItem) == ["VI-11", "VI-31", "M-06", "VI-23", "DBT-13"]
    assert _sync29.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["VI-11"].status, by["VI-11"].progress, by["VI-11"].pr) == ("done", 100, "#583 #599")
    assert (by["VI-31"].status, by["VI-31"].pr) == ("done", "#583 #599")
    assert (by["M-06"].status, by["M-06"].pr) == ("done", "#602")
    assert (by["VI-23"].status, by["VI-23"].progress) == ("done", 100)
    assert (by["DBT-13"].status, by["DBT-13"].progress) == ("doing", 50)


def test_0029_closes_own01_by_the_owners_direct_verification_without_any_session_action():
    _item("OWN-01", "todo", 0, gate="owner")
    assert _sync29.sync(RoadmapItem) == ["OWN-01"]
    assert _sync29.sync(RoadmapItem) == []
    own01 = RoadmapItem.objects.get(code="OWN-01")
    assert (own01.status, own01.progress, own01.gate) == ("done", 100, "")
    assert "بتحقّق المالك المباشر" in own01.note and "غيرُ موجودٍ على الخدمات الثلاث" in own01.note
    assert "لم يُنفَّذ إجراءٌ من الجلسات" in own01.note


def test_0029_leaves_an_own01_the_developer_moved():
    _item("OWN-01", "doing", 40, gate="owner")
    assert _sync29.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="OWN-01").gate == "owner"


def test_0029_records_the_vi11_measurements_with_their_reservations_and_scope():
    _item("VI-11", "doing", 50, pr="#583")
    _sync29.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="VI-11").note
    assert "منشوران على الإنتاج ضمن main@ff70a32" in note and "V-K19 من 4 إلى 0" in note
    assert "−46,339 بايتاً" in note and "لم يُقَس على الإنتاج قبل النشر" in note
    assert "لم يُقَس:" in note and "VD3/VD4" in note and "خارجَ معيار الإغلاق" in note


def test_0029_records_m06_as_published_with_its_measured_cost_and_unverified_device_parts():
    _item("M-06", "todo", 0)
    _sync29.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="M-06").note
    assert "منشورٌ على الإنتاج ضمن main@ff70a32" in note and "44×44" in note and "32×32" in note
    assert "375: 150 ← 84px" in note and "M-05c" in note and "صافي CSS −21 بايتاً" in note
    assert "لم يُتحقَّق:" in note and "MK10 = نعم" in note


def test_0029_marks_vi23_as_a_local_measurement_and_dbt13_progress_as_the_owners_suggestion():
    _item("VI-23", "todo", 0)
    _item("DBT-13", "blocked", 0)
    _sync29.sync(RoadmapItem)
    vi23 = RoadmapItem.objects.get(code="VI-23").note
    assert "بياناتٌ محلّيّة لا إنتاج" in vi23 and "تحفّظان" in vi23 and "ولا قياسَ على الإنتاج" in vi23
    dbt13 = RoadmapItem.objects.get(code="DBT-13").note
    assert "2,466" in dbt13 and "معيارٌ من اثنين مقيس" in dbt13 and "اقتراحٌ لا قياس" in dbt13


def test_0029_leaves_items_the_developer_moved():
    _item("VI-11", "done", 100)
    _item("M-06", "doing", 60)
    _item("DBT-13", "doing", 20)
    assert _sync29.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="VI-11").note == ""


def test_0029_never_overflows_the_pr_field_limit():
    crowded = " ".join(f"#{n}" for n in range(500, 513))
    _item("VI-11", "doing", 50, pr=crowded)
    assert _sync29.sync(RoadmapItem) == ["VI-11"]
    assert RoadmapItem.objects.get(code="VI-11").pr == crowded


def test_0029_redefines_own30_by_the_owners_decision_and_assigns_it_for_oct_2():
    from datetime import date

    _item(
        "OWN-30",
        "todo",
        0,
        title="سقّاطةُ mypy تفشل على main نفسها الآن، بمعزلٍ عن أيّ فرعٍ من فروعي",
        criterion="تحديدٌ من لمس كلّ ملفٍّ",
        gate="owner",
    )
    assert _sync29.redefine(RoadmapItem) == ["OWN-30"]
    assert _sync29.redefine(RoadmapItem) == []
    own30 = RoadmapItem.objects.get(code="OWN-30")
    assert own30.title.startswith("توحيدُ إصدار mypy بين التطوير وCI")
    assert "mypy==1.10.0" in own30.criterion and "dependabot.yml" in own30.criterion
    assert "1,735 كـCI" in own30.criterion and "لا `--update` بغير إصدار CI" in own30.criterion
    assert (own30.start_date, own30.end_date) == (date(2026, 10, 2), date(2026, 10, 2))
    assert own30.gate == "" and "قرارُ المالك 2026-09-25" in own30.date_basis
    assert (own30.status, own30.progress) == ("todo", 0)


def test_0029_leaves_an_own30_the_developer_rewrote_or_moved():
    _item("OWN-30", "todo", 0, title="عنوانٌ حرّره المطوّر", gate="owner")
    assert _sync29.redefine(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="OWN-30").title == "عنوانٌ حرّره المطوّر"
    RoadmapItem.objects.filter(code="OWN-30").update(
        title="سقّاطةُ mypy تفشل على main نفسها", status="doing", progress=30
    )
    assert _sync29.redefine(RoadmapItem) == []


def test_0029_creates_the_two_approved_mobile_items_open_and_undated_and_never_overwrites():
    assert _sync29.add_new_items(RoadmapItem) == ["M-05c", "M-19"]
    assert _sync29.add_new_items(RoadmapItem) == []
    m05c = RoadmapItem.objects.get(code="M-05c")
    m19 = RoadmapItem.objects.get(code="M-19")
    # M-05c مقترَحٌ مفتوحٌ لا يبدأ قبل القرار، وM-19 حسمه المالكُ فقيدُ التنفيذ (مؤجَّلُ التشغيل للذاكرة).
    assert (m05c.status, m05c.progress) == ("todo", 0)
    assert (m19.status, m19.progress) == ("doing", 0)
    for item in (m05c, m19):
        assert (item.lane, item.src) == ("mobile", "M")
        assert item.start_date is None and item.end_date is None
    assert (m05c.sort_order, m19.sort_order) == (726, 727)
    assert "سجّله المالكُ بنداً مقترَحاً مفتوحاً" in m05c.note
    assert m05c.deps == "M-06" and "60px عند 320px" in m05c.criterion
    assert "عددُ الصفحات ذات العيب المسجَّل" in m19.criterion
    assert "حسمه المالكُ لجلسة الخارطة مباشرةً" in m19.note and "مؤجَّلُ التشغيل للذاكرة" in m19.note
    assert "Chromium وحدَه" in m19.note and "WebKit يحتاج إذنَ المالك" in m19.note
    assert "C:/" not in m19.note
    RoadmapItem.objects.filter(code="M-19").update(status="doing", title="حرّره المطوّر")
    assert _sync29.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="M-19").title == "حرّره المطوّر"


def test_0029_adds_each_note_once_without_touching_state_dates_or_gates():
    from datetime import date

    codes = []
    for code, _line in _sync29.NOTES:
        if code not in codes:
            codes.append(code)
            _item(
                code,
                "doing",
                40,
                start_date=date(2026, 10, 1),
                end_date=date(2026, 10, 9),
                gate="owner",
            )
    assert _sync29.sync_notes(RoadmapItem) == [code for code, _l in _sync29.NOTES]
    assert _sync29.sync_notes(RoadmapItem) == []
    for item in RoadmapItem.objects.all():
        assert (item.status, item.progress, item.gate) == ("doing", 40, "owner"), item.code
        assert (str(item.start_date), str(item.end_date)) == ("2026-10-01", "2026-10-09")


def test_0029_states_that_vi24_and_own20_and_dbt46_proposals_are_not_the_owners_decisions():
    notes = dict(_sync29.NOTES)
    assert "لم يقرّها المالك" in notes["VI-24"]
    # OWN-20 مُغلَقٌ أصلاً (0010) وقرأه 8096 مُغلَقاً على الإنتاج؛ والأدلّةُ المحلّيّةُ لا تُوسَم مطابقةً للإنتاج.
    assert "والبندُ مُغلَقٌ أصلاً" in notes["OWN-20"] and "فلم يتحقّق منها أحدٌ" in notes["OWN-20"]
    assert "محلّيّاً لا على الإنتاج" in notes["OWN-20"]
    assert "لم يُعتمد ترتيبُه" in notes["DBT-46"]
    assert "معيارُ قبولٍ مقترَح" in notes["REP-18"] and "لم يُعتمد" in notes["REP-18"]
    # قياساتُ مسار الديون والتشغيل تُسجَّل بمصدرها وتاريخها.
    assert "1,735 في 160 ملفّاً" in notes["DBT-01"] and "5,728" in notes["DBT-03"]
    assert "29 موقعاً" in notes["DBT-04"] and "سبعَ" in notes["REP-18"]
    # مراقبُ Sentry Uptime فعّالٌ على الإنتاج وقد كشف سقوطاً فعليّاً (8203، ثلاثةُ تصحيحات): DONE-07 بلا تصحيح، ووصولُ بريده للمالك لم يتأكّد.
    assert "الشقُّ الخارجيّ قائم" in notes["DONE-07"] and "فلا تصحيحَ" in notes["DONE-07"]
    assert (
        "كشف سقوطاً فعليّاً يوم 2026-09-17" in notes["DONE-07"] and "لا يصمد" not in notes["DONE-07"]
    )
    assert (
        "ووصولُه إلى المالك لم يتأكّد بعد" in notes["DONE-07"]
        and "لم يُختبر قطّ" not in notes["DONE-07"]
    )
    assert "معطَّلٌ بلا أيّ check-in" in notes["U-07"]
    assert "غيرُ ممكنٍ الآن" in notes["REP-17"] and "قرارُ المالك:" in notes["REP-17"]
    assert "لا «تمديد Uptime»" in notes["REP-17"] and "مقعدُ Cron" in notes["REP-17"]
    assert "ولا يُعدَّل RK8" in notes["REP-17"] and "التي لم تُختبر" not in notes["REP-17"]
    assert "وصولُ بريد الإنذار إلى المالك لم يتأكّد بعد" in notes["REP-17"]


def test_0029_skips_a_note_for_an_absent_item_and_forwards_is_idempotent_on_an_empty_database():
    assert _sync29.sync_notes(RoadmapItem) == []
    _sync29.forwards(_Apps29, None)
    assert RoadmapItem.objects.count() == 0
    _item("VI-11", "doing", 50, pr="#583")
    _item("VI-31", "todo", 0)
    _item("DBT-13", "blocked", 0)
    _item("U-31", "todo", 0)
    _item("OWN-01", "todo", 0, gate="owner")
    _item("OWN-30", "todo", 0, title="سقّاطةُ mypy تفشل على main نفسها", gate="owner")
    _sync29.forwards(_Apps29, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "gate", "title", "note", "sort_order"
            )
        )

    first = snapshot()
    _sync29.forwards(_Apps29, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["M-05c", "M-19"]).count() == 2


def test_0029_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0029_sync_items_2026_09_25h").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)
    assert "تعليق نشر" not in body and "معلَّق النشر" not in body and "نشرُ main معلَّق" not in body


# ── 0030: ما نُشر على main@5877f35 (#616 #619 #622 #604 #620) وقراراتُ المالك المؤكَّدة بعد 0029 ──

_sync30 = importlib.import_module("roadmap.migrations.0030_sync_items_2026_09_25i")


class _Apps30:
    @staticmethod
    def get_model(_app, name):
        return RoadmapItem


def test_0030_closes_the_four_published_items_only_from_their_expected_states():
    _item("M-02", "todo", 0)
    _item("VI-35", "todo", 0)
    _item("DBT-24", "todo", 0)
    _item("REP-07", "doing", 60)
    assert _sync30.sync(RoadmapItem) == ["M-02", "VI-35", "DBT-24", "REP-07"]
    assert _sync30.sync(RoadmapItem) == []
    by = {i.code: (i.status, i.progress, i.pr) for i in RoadmapItem.objects.all()}
    assert by == {
        "M-02": ("done", 100, "#616"),
        "VI-35": ("done", 100, "#619"),
        "DBT-24": ("done", 100, "#622"),
        "REP-07": ("done", 100, "#604"),
    }


def test_0030_records_what_was_measured_and_what_was_not():
    for code, status, progress in (
        ("M-02", "todo", 0),
        ("VI-35", "todo", 0),
        ("DBT-24", "todo", 0),
        ("REP-07", "doing", 60),
    ):
        _item(code, status, progress)
    _sync30.sync(RoadmapItem)
    notes = {i.code: i.note for i in RoadmapItem.objects.all()}
    assert "منشور (#616" in notes["M-02"] and "6 من 6 إلى 0 من 6" in notes["M-02"]
    assert (
        "تحفّظان" in notes["M-02"] and "MK1" in notes["M-02"] and "جهاز لمسٍ حقيقيّ" in notes["M-02"]
    )
    assert "تسعةُ أرقامٍ متقادمة لا ستّة" in notes["VI-35"] and "لقطةٌ مؤرَّخةٌ عمداً" in notes["VI-35"]
    assert "breach_assigned" in notes["DBT-24"] and "بلا هجرةٍ ولا متغيّرِ بيئة" in notes["DBT-24"]
    assert "14 اختباراً" in notes["DBT-24"] and "على حدّ الحجم" in notes["DBT-24"]
    assert "RK5 يُسجَّل مؤشّراً في الهجرة التالية" in notes["REP-07"] and "REP-07b" in notes["REP-07"]
    assert "خارجَ معيار هذا البند" in notes["REP-07"]


def test_0030_leaves_items_the_developer_moved():
    _item("M-02", "doing", 40)
    _item("VI-35", "done", 100)
    _item("DBT-24", "doing", 20)
    _item("REP-07", "doing", 80)
    assert _sync30.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-07").progress == 80


def test_0030_never_overflows_the_pr_field_limit():
    crowded = " ".join(f"#{n}" for n in range(500, 513))
    _item("M-02", "todo", 0, pr=crowded)
    assert _sync30.sync(RoadmapItem) == ["M-02"]
    assert RoadmapItem.objects.get(code="M-02").pr == crowded


def test_0030_creates_the_four_new_items_once_and_never_overwrites():
    from datetime import date

    assert _sync30.add_new_items(RoadmapItem) == ["N-042", "N-043", "PRP-02a", "PRP-04a"]
    assert _sync30.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    n42, n43, p02a, p04a = by["N-042"], by["N-043"], by["PRP-02a"], by["PRP-04a"]
    assert (n42.lane, n42.status, n42.progress, n42.src) == ("ops", "doing", 0, "NEW")
    assert (n42.start_date, n42.end_date) == (date(2026, 9, 25), date(2026, 9, 26))
    assert "قبل الأحد 09-27 07:00 الدوحة" in n42.date_basis and n42.effort == 0.5
    assert "collectstatic" in n42.note and "قرارُ المالك (2026-09-25، مباشرةً)" in n42.note
    assert "المنفِّذ: مقعدُ المنصّة" in n42.note and "لا وسمَ «نشر-عاجل»" in n42.note
    assert "staticfiles.json" in n42.criterion and "تتحقّق جلسةُ النشر" in n42.criterion
    assert (n43.lane, n43.status, n43.progress, n43.pr) == ("backend", "doing", 33, "#620")
    assert n43.start_date is None and n43.end_date is None
    assert "التقدّم 33% = جزءٌ من ثلاثة منشور — اشتقاقٌ لا قياس" in n43.note
    assert "ولا يُوسم منجَزاً كلّياً" in n43.note and "لم يُمنح أحدٌ شيئاً بعد" in n43.criterion
    assert (p02a.lane, p02a.status, p02a.gate, p02a.deps) == ("product", "todo", "owner", "PRP-02")
    assert "بلا اسمٍ ولا رقم رخصة" in p02a.title and "check_license_expiry" in p02a.note
    assert (p04a.lane, p04a.status, p04a.gate) == ("product", "todo", "")
    assert "تحذيراتٌ ظاهرةٌ لا منع" in p04a.title and "لا يُمنع حفظُ زيارةٍ وقعت فعلاً" in p04a.criterion
    assert [i.sort_order for i in (n42, n43, p02a, p04a)] == [731, 732, 733, 734]
    for item in (n42, n43, p02a, p04a):
        assert len(item.date_basis) <= 120 and item.note.startswith("[2026-09-25]")


def test_0030_does_not_overwrite_an_existing_new_item():
    _item("N-042", "done", 100, title="أنشأه المطوّر يدوياً")
    assert _sync30.add_new_items(RoadmapItem) == ["N-043", "PRP-02a", "PRP-04a"]
    assert RoadmapItem.objects.get(code="N-042").title == "أنشأه المطوّر يدوياً"


def test_0030_restates_prp03_and_vi53_by_the_owners_decision():
    _item(
        "PRP-03",
        "todo",
        0,
        title="مقترح: لوحة نواقص بيانات التقييم (بلا تاريخ مباشرة)",
        effort=2.0,
        gate="owner",
    )
    _item(
        "VI-53",
        "todo",
        0,
        title="اسمُ المنتج بصيغةٍ واحدة (12+ صيغةً اليوم) والمانيفستان متّسقان",
        effort=2.0,
    )
    assert _sync30.restate(RoadmapItem) == ["PRP-03", "VI-53"]
    assert _sync30.restate(RoadmapItem) == []
    prp03 = RoadmapItem.objects.get(code="PRP-03")
    assert prp03.title.startswith("مقترح: حقلُ تاريخ المباشرة وإدخالُه") and prp03.effort == 1.0
    assert "**بلا أثرٍ آليّ**" in prp03.criterion and "nullable" in prp03.criterion
    assert "بعد وصول ردّ النائب الأكاديميّ" in prp03.note and "أربعةُ استعمالات" in prp03.note
    assert "ولا يُنسخ تاريخُ أيّ شخصٍ إلى المستودع" in prp03.criterion
    vi53 = RoadmapItem.objects.get(code="VI-53")
    assert "نحو خمسِ صيغٍ مرئيّةٍ اليوم لا 12+" in vi53.title and vi53.effort == 2.0
    assert (
        "المانيفستُ العامّ يبقى باسم المدرسة" in vi53.criterion
        and "بلا تعليقات الشيفرة" in vi53.criterion
    )
    assert "school.name" in vi53.note and "يُضيّق نطاقَ VD6 دون تغيير حسمه" in vi53.note
    assert "لا رفعَ لـCACHE_NAME" in vi53.note and "(≈10-09)" in vi53.note


def test_0030_leaves_a_restatement_the_developer_rewrote_or_moved():
    _item("PRP-03", "todo", 0, title="عنوانٌ حرّره المطوّر")
    _item("VI-53", "doing", 30, title="اسمُ المنتج بصيغةٍ واحدة (12+ صيغةً اليوم)")
    assert _sync30.restate(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="PRP-03").title == "عنوانٌ حرّره المطوّر"


def test_0030_adds_the_fifth_source_to_own04_only_while_its_criterion_is_untouched():
    old = "المصادر الأربعة في مجلّد الوثائق الوزاريّة"
    _item("OWN-04", "todo", 0, criterion=old)
    assert _sync30.amend_criteria(RoadmapItem) == ["OWN-04"]
    assert _sync30.amend_criteria(RoadmapItem) == []
    own04 = RoadmapItem.objects.get(code="OWN-04")
    assert "أصلُ استمارة الزيارة الصفّيّة" in own04.criterion and "مصدرٌ خامس" in own04.note
    RoadmapItem.objects.filter(code="OWN-04").delete()
    _item("OWN-04", "todo", 0, criterion="صيغةٌ حرّرها المطوّر")
    assert _sync30.amend_criteria(RoadmapItem) == []


def test_0030_moves_the_owner_decided_dates_and_records_why():
    from datetime import date

    _item("LAY-07", "todo", 0, start_date=date(2026, 12, 1), end_date=date(2026, 12, 17))
    _item("Q-05", "todo", 0, start_date=date(2026, 10, 14), end_date=date(2026, 10, 20))
    _item("VI-24", "todo", 0, start_date=date(2026, 11, 2), end_date=date(2026, 12, 17))
    _item("VI-53", "todo", 0, start_date=date(2026, 12, 6), end_date=date(2026, 12, 9))
    _item("PRP-01", "todo", 0, start_date=date(2027, 5, 15), end_date=date(2027, 5, 15))
    assert _sync30.move_dates(RoadmapItem) == ["LAY-07", "Q-05", "VI-24", "VI-53", "PRP-01"]
    assert _sync30.move_dates(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["LAY-07"].start_date, by["LAY-07"].end_date) == (
        date(2026, 11, 8),
        date(2027, 1, 21),
    )
    assert (by["Q-05"].start_date, by["Q-05"].end_date) == (date(2026, 11, 8), date(2026, 11, 19))
    assert (by["VI-24"].start_date, by["VI-24"].end_date) == (date(2026, 12, 7), date(2026, 12, 17))
    assert (by["VI-53"].start_date, by["VI-53"].end_date) == (date(2026, 10, 8), date(2026, 10, 9))
    assert (by["PRP-01"].start_date, by["PRP-01"].end_date) == (
        date(2027, 4, 15),
        date(2027, 5, 15),
    )
    assert "حملةٌ واحدةٌ بجولتين" in by["LAY-07"].note and "الميسِّرُ: المالكُ بنفسه" in by["LAY-07"].note
    assert "11-08..11-19" in by["Q-05"].note and "بوّابةَ Q-ب" in by["Q-05"].note
    assert "النهايةُ (12-17) لم تُعدَّل" in by["VI-24"].note and "بعد LAY-05" in by["VI-24"].note
    assert "اشتقاقٌ من اقتراح 8209" in by["VI-53"].note and "بدايتُه 2027-04-15" in by["PRP-01"].note
    for item in by.values():
        assert len(item.date_basis) <= 120


def test_0030_leaves_a_date_the_developer_moved():
    from datetime import date

    _item("LAY-07", "todo", 0, start_date=date(2026, 12, 3), end_date=date(2026, 12, 20))
    _item("VI-24", "doing", 10, start_date=date(2026, 11, 2), end_date=date(2026, 12, 17))
    assert _sync30.move_dates(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="LAY-07").end_date == date(2026, 12, 20)


def test_0030_blocks_prp04_and_prp05_by_owner_decision_and_links_them_to_own04():
    _item("PRP-04", "todo", 0)
    _item("PRP-05", "todo", 0)
    assert _sync30.set_statuses(RoadmapItem) == ["PRP-04", "PRP-05"]
    assert _sync30.set_statuses(RoadmapItem) == []
    assert _sync30.set_deps(RoadmapItem) == ["PRP-04", "PRP-05"]
    assert _sync30.set_deps(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["PRP-04"].status, by["PRP-04"].deps) == ("blocked", "OWN-04")
    assert (by["PRP-05"].status, by["PRP-05"].deps) == ("blocked", "OWN-04")
    assert "قُسِّم البند" in by["PRP-04"].note and "PRP-04ب" in by["PRP-04"].note
    assert "لا منجزاً" in by["PRP-05"].note and "نموذج 51" in by["PRP-05"].note
    assert "فلا يُبنى قبل النموذج" in by["PRP-05"].note


def test_0030_leaves_prp_items_the_developer_moved_or_linked_elsewhere():
    _item("PRP-04", "doing", 20, deps="X-1")
    _item("PRP-05", "todo", 0, deps="U-38")
    assert _sync30.set_statuses(RoadmapItem) == ["PRP-05"]
    assert _sync30.set_deps(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="PRP-04").status == "doing"
    assert RoadmapItem.objects.get(code="PRP-05").deps == "U-38"


def test_0030_lifts_the_owner_gate_only_where_it_is_the_owner_gate():
    _item("PRP-01", "todo", 0, gate="owner")
    _item("PRP-03", "todo", 0, gate="owner")
    _item("PRP-06", "deferred", 0, gate="owner")
    _item("VI-53", "todo", 0, gate="other")
    assert _sync30.clear_gates(RoadmapItem) == ["PRP-01", "PRP-03", "PRP-06"]
    assert RoadmapItem.objects.get(code="VI-53").gate == "other"
    assert _sync30.clear_gates(RoadmapItem) == []


def test_0030_corrects_the_stale_vi24_statement_and_adds_the_prp02_correction_once():
    _item("VI-24", "todo", 0, note="توصيةُ مسار سطح المكتب — **لم يقرّها المالك**: يبدأ بعد LAY-05")
    assert _sync30.correct(RoadmapItem) == ["VI-24"]
    assert _sync30.correct(RoadmapItem) == []
    note = RoadmapItem.objects.get(code="VI-24").note
    assert "لم يقرّها المالك" not in note and "أقرّها المالكُ (2026-09-25، مباشرةً" in note
    _item("PRP-02", "todo", 0, note="غير عاجل: مهلة الحرمان الفعليّة 2029–2030")
    _item("REP-11", "todo", 0, gate="owner")
    assert _sync30.sync_notes(RoadmapItem) == ["PRP-02", "REP-11"]
    assert _sync30.sync_notes(RoadmapItem) == []
    prp02 = RoadmapItem.objects.get(code="PRP-02").note
    assert "تخصّ من **لم يحصل** على الرخصة" in prp02 and "«ضعيف» نافذٌ بنصّ المادة 19" in prp02
    assert "غيرُ مجدولةٍ في shschool/celery.py" in prp02 and "PRP-02a" in prp02
    assert "لم يُعتمد" in RoadmapItem.objects.get(code="REP-11").note


def test_0030_skips_an_absent_item_and_forwards_is_idempotent_on_an_empty_database():
    assert _sync30.sync_notes(RoadmapItem) == []
    _sync30.forwards(_Apps30, None)
    assert RoadmapItem.objects.count() == 0
    _item("M-02", "todo", 0)
    _item("REP-07", "doing", 60)
    _item("PRP-04", "todo", 0)
    _item("PRP-05", "todo", 0)
    _item("PRP-01", "todo", 0, gate="owner")
    _sync30.forwards(_Apps30, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "gate", "deps", "title", "note", "sort_order"
            )
        )

    first = snapshot()
    _sync30.forwards(_Apps30, None)
    assert snapshot() == first
    assert (
        RoadmapItem.objects.filter(code__in=["N-042", "N-043", "PRP-02a", "PRP-04a"]).count() == 4
    )


def test_0030_new_item_codes_and_orders_do_not_collide_with_any_earlier_block():
    codes = [row[0] for row in _sync30.NEW_ITEMS]
    orders = [row[-1] for row in _sync30.NEW_ITEMS]
    assert len(set(codes)) == len(codes) and len(set(orders)) == len(orders)
    assert min(orders) > 730


def test_0030_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0030_sync_items_2026_09_25i").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "بالبصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)
    assert "تعليق نشر" not in body and "معلَّق النشر" not in body and "نشرُ main معلَّق" not in body


# ── 0031: قراءاتُ المؤشّرات (2026-09-25) وDK1..DK5 وتوافرُ الإنتاج وإعادةُ تعريف PK18 وV-K38 ──

_sync31 = importlib.import_module("roadmap.migrations.0031_kpi_readings_2026_09_25")


class _Apps31:
    @staticmethod
    def get_model(_app, name):
        return RoadmapKpi if name == "RoadmapKpi" else RoadmapItem


def _named_kpi(code, name, current, measured_at, **kw):
    return RoadmapKpi.objects.create(
        code=code,
        lane="quality",
        name=name,
        baseline=current,
        current=current,
        measured_at=measured_at,
        **kw,
    )


def test_0031_records_readings_only_from_the_expected_states_and_keeps_the_history():
    from datetime import date

    _kpi(
        "V-K01",
        248203.0,
        date(2026, 9, 21),
        source="لوحة الهويّة K01",
        history=[{"d": "2026-09-21", "v": 248203.0}],
    )
    _kpi("MK3", None, None, source="خطّة الجوال K3")
    assert _sync31.sync_kpis(RoadmapKpi) == ["V-K01", "MK3"]
    assert _sync31.sync_kpis(RoadmapKpi) == []
    vk01 = RoadmapKpi.objects.get(code="V-K01")
    assert (vk01.current, vk01.measured_at) == (259134.0, date(2026, 9, 25))
    assert vk01.history == [{"d": "2026-09-21", "v": 248203.0}, {"d": "2026-09-25", "v": 259134.0}]
    assert "259,134" in vk01.source and "261,568 على ff70a32f" in vk01.source
    mk3 = RoadmapKpi.objects.get(code="MK3")
    assert (mk3.current, mk3.measured_at) == (0.0, date(2026, 9, 25))
    assert mk3.history == [{"d": "2026-09-25", "v": 0.0}] and "أدنى خطٍّ 12px" in mk3.source


def test_0031_replaces_a_stale_not_measured_source_and_clears_the_reason():
    from datetime import date

    _kpi(
        "PK14",
        None,
        date(2026, 9, 21),
        source="D1 — لم يُقَس (يحتاج متصفّحاً)",
        why="يحتاج متصفّحاً",
    )
    assert _sync31.sync_kpis(RoadmapKpi) == ["PK14"]
    pk14 = RoadmapKpi.objects.get(code="PK14")
    assert pk14.current == 66.0 and pk14.why == ""
    assert "لم يُقَس" not in pk14.source and "محلّيّ لا إنتاج" in pk14.source
    assert pk14.source.startswith("D1 — 8207")


def test_0031_keeps_the_source_when_the_reference_would_overflow_255():
    from datetime import date

    long_source = "س" * 250
    _kpi("V-K02", 14.0, date(2026, 9, 21), source=long_source)
    assert _sync31.sync_kpis(RoadmapKpi) == ["V-K02"]
    vk02 = RoadmapKpi.objects.get(code="V-K02")
    assert vk02.current == 17.0 and vk02.source == long_source


def test_0031_leaves_a_kpi_that_was_remeasured():
    from datetime import date

    _kpi("V-K02", 15.0, date(2026, 9, 23))
    assert _sync31.sync_kpis(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="V-K02").current == 15.0


def test_0031_mirrors_carry_the_value_of_their_origin():
    values = {row[0]: row[2] for row in _sync31.KPI_UPDATES}
    assert values["V-K01"] == values["MK14"] == 259134.0
    assert round(values["V-K01"] / 1024, 1) == values["PK10"]
    assert values["PK14"] == values["V-D1"] == 66.0
    assert values["PK6"] == values["UK10"] == 1735.0
    assert values["V-C1"] == values["PK11"] and values["PK9"] == values["V-A1"] == 1.0
    assert values["PK8"] == 0.0  # مرآة MK1 (صفرٌ بعد #600)


def test_0031_yes_no_readings_use_one_for_yes_and_zero_for_no():
    values = {row[0]: row[2] for row in _sync31.KPI_UPDATES}
    assert (values["MK6"], values["MK10"], values["MK16"], values["MK21"]) == (0.0, 1.0, 1.0, 1.0)


def test_0031_creates_the_five_debt_kpis_and_the_availability_kpi_once():
    from datetime import date

    assert _sync31.add_kpis(RoadmapKpi) == ["DK1", "DK2", "DK3", "DK4", "DK5", "OPK1"]
    assert _sync31.add_kpis(RoadmapKpi) == []
    by = {k.code: k for k in RoadmapKpi.objects.all()}
    assert [by[c].current for c in ("DK1", "DK2", "DK3", "DK4", "DK5")] == [
        11.0,
        5728.0,
        38.0,
        158.0,
        23.0,
    ]
    assert all(
        by[c].lane == "debt" and by[c].direction == "down"
        for c in ("DK1", "DK2", "DK3", "DK4", "DK5")
    )
    assert (by["DK1"].baseline, by["DK1"].target, by["DK2"].baseline) == (13.0, 0.0, 7082.0)
    assert by["DK3"].target is None and "لا زيادة" in by["DK3"].target_text
    assert by["DK1"].history == [{"d": "2026-09-25", "v": 11.0}] and by["DK1"].measured_at == date(
        2026, 9, 25
    )
    assert "main@ff70a32f" in by["DK5"].source and "8208" in by["DK5"].source
    opk1 = by["OPK1"]
    assert (opk1.lane, opk1.direction, opk1.unit, opk1.current, opk1.target) == (
        "ops",
        "up",
        "pct",
        99.573,
        None,
    )
    assert "لا هدفَ رقميّاً إلّا بقرار المالك" in opk1.target_text and "14:35" in opk1.source
    assert len(opk1.source) <= 255 and all(len(k.source) <= 255 for k in by.values())


def test_0031_does_not_overwrite_an_existing_kpi():
    _kpi("DK1", 3.0, None, source="أنشأه المطوّر")
    assert _sync31.add_kpis(RoadmapKpi) == ["DK2", "DK3", "DK4", "DK5", "OPK1"]
    assert RoadmapKpi.objects.get(code="DK1").current == 3.0


def test_0031_restates_pk18_and_vk38_by_the_owners_definition_and_only_once():
    from datetime import date

    _named_kpi(
        "PK18",
        "الوثائق الأربع للحوكمة الموقّعة",
        0.0,
        date(2026, 9, 21),
        source="الخطة الموحّدة K21",
        history=[{"d": "2026-09-21", "v": 0.0}],
    )
    _named_kpi("V-K38", "صيغُ اسم المنتج وصيغُ «حفظ»", None, None, source="خطّةُ إصلاح الهويّة")
    assert _sync31.restate_kpis(RoadmapKpi) == ["PK18", "V-K38"]
    assert _sync31.restate_kpis(RoadmapKpi) == []
    pk18 = RoadmapKpi.objects.get(code="PK18")
    assert pk18.name.startswith("الوثائقُ الأربع للحوكمة الحيّة") and "90 يوماً" in pk18.name
    assert (pk18.current, pk18.measured_at) == (0.0, date(2026, 9, 25))
    assert pk18.history == [{"d": "2026-09-21", "v": 0.0}, {"d": "2026-09-25", "v": 0.0}]
    assert "تعريفٌ مؤكَّدٌ من المالك 09-25" in pk18.source
    vk38 = RoadmapKpi.objects.get(code="V-K38")
    assert "بلا تعليقات الشيفرة" in vk38.name and vk38.current is None
    assert (
        vk38.baseline_text.startswith("نحو 5 صيغٍ مرئيّة")
        and "لم يُقَس بعدُ بالتعريف الجديد" in vk38.why
    )
    assert "12+ يشمل تعليقاتِ الشيفرة" in vk38.source


def test_0031_leaves_a_kpi_the_developer_renamed():
    _named_kpi("PK18", "اسمٌ حرّره المطوّر", 0.0, None)
    assert _sync31.restate_kpis(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="PK18").name == "اسمٌ حرّره المطوّر"


def test_0031_appends_the_item_notes_once_and_skips_an_absent_item():
    _item("DBT-36", "todo", 0)
    assert _sync31.sync_item_notes(RoadmapItem) == ["DBT-36"]
    assert _sync31.sync_item_notes(RoadmapItem) == []
    dbt36 = RoadmapItem.objects.get(code="DBT-36").note
    assert "23,635 بايتاً" in dbt36 and "259,134" in dbt36 and "لم يُحسم تعريفُ" in dbt36
    _item("N-042", "doing", 0)
    assert _sync31.sync_item_notes(RoadmapItem) == ["N-042"]
    n042 = RoadmapItem.objects.get(code="N-042").note
    assert "#621" in n042 and "العَرَضُ" in n042 and "العلّةُ البنيويّة باقية" in n042
    assert "لا بندَ مستقلّ لـ#621" in n042 and "لم يُقَس بعدُ" in n042


def test_0031_corrects_the_n043_grant_statement_and_records_the_measurement():
    _sync30.add_new_items(RoadmapItem)
    assert _sync31.correct_fields(RoadmapItem) == ["N-043"]
    assert _sync31.correct_fields(RoadmapItem) == []
    n43 = RoadmapItem.objects.get(code="N-043")
    assert "لم يُمنح أحدٌ شيئاً بعد" not in n43.criterion
    assert "مُنحت لمعلّمَين بيد المالك مساء 2026-09-25" in n43.criterion
    assert "يبقى منحُ القدرة (خطوةُ المالك" not in n43.note
    assert "تمّ بيد المالك مساء 2026-09-25" in n43.note
    assert "ويبقى الجزءان ب وج" in n43.note
    assert _sync31.sync_item_notes(RoadmapItem) == ["N-042", "N-043"]
    n43.refresh_from_db()
    assert "منحَين فعّالين" in n43.note and "بلا تأثّرٍ بوقف المنسّقين" in n43.note
    assert "فلا يُوسم البندُ منجَزاً كلّياً" in n43.note
    assert (n43.status, n43.progress) == ("doing", 33)


def test_0031_leaves_an_n043_the_developer_rewrote():
    _item("N-043", "doing", 33, criterion="معيارٌ كتبه المطوّر", note="ملاحظةٌ كتبها المطوّر")
    assert _sync31.correct_fields(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-043").criterion == "معيارٌ كتبه المطوّر"


def test_0031_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    from datetime import date

    _sync31.forwards(_Apps31, None)
    assert RoadmapKpi.objects.count() == 0
    _item("DBT-36", "todo", 0)
    _kpi("V-K01", 248203.0, date(2026, 9, 21), source="لوحة الهويّة K01")
    _named_kpi("PK18", "الوثائق الأربع للحوكمة الموقّعة", 0.0, date(2026, 9, 21))
    _sync31.forwards(_Apps31, None)

    def snapshot():
        return list(
            RoadmapKpi.objects.order_by("code").values_list(
                "code", "name", "current", "measured_at", "source", "why", "history", "sort_order"
            )
        ) + list(RoadmapItem.objects.order_by("code").values_list("code", "note"))

    first = snapshot()
    _sync31.forwards(_Apps31, None)
    assert snapshot() == first
    assert RoadmapKpi.objects.filter(code__in=["DK1", "DK5", "OPK1"]).count() == 3


def test_0031_new_kpi_codes_and_orders_do_not_collide():
    codes = [row[0] for row in _sync31.NEW_KPIS]
    orders = [row[-1] for row in _sync31.NEW_KPIS]
    assert len(set(codes)) == len(codes) and len(set(orders)) == len(orders)
    assert min(orders) > 442 and not any(code.startswith("PK") for code in codes)


def test_0031_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0031_kpi_readings_2026_09_25").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "بالبصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0032: ما نُشر على main@a213d3c (#610 #611 #612 #613 #618) ──

_sync32 = importlib.import_module("roadmap.migrations.0032_sync_items_2026_09_25j")


class _Apps32:
    @staticmethod
    def get_model(_app, name):
        return RoadmapDecision if name == "RoadmapDecision" else RoadmapItem


def test_0032_closes_u20_and_moves_u40_only_from_their_expected_states():
    _item("U-20", "todo", 0)
    _item("U-40", "todo", 0)
    assert _sync32.sync(RoadmapItem) == ["U-20", "U-40"]
    assert _sync32.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["U-20"].status, by["U-20"].progress, by["U-20"].pr) == ("done", 100, "#612")
    assert (by["U-40"].status, by["U-40"].progress, by["U-40"].pr) == ("doing", 33, "#613")


def test_0032_records_what_was_not_verified_and_never_calls_u40_done():
    _item("U-20", "todo", 0)
    _item("U-40", "todo", 0)
    _sync32.sync(RoadmapItem)
    u20 = RoadmapItem.objects.get(code="U-20").note
    assert "75 اختباراً" in u20 and "نقلٌ لا تأكيدٌ مباشرٌ لجلسة الخارطة" in u20
    assert "لم يُتحقَّق:" in u20 and "معاينةُ حقل التاريخ بصريّاً" in u20
    u40 = RoadmapItem.objects.get(code="U-40").note
    assert "الكودُ منشورٌ" in u40 and "لا أثرَ حيّاً حتى تُضاف الأحداث" in u40
    assert "**مشتقّةٌ**" in u40 and "لا من نشرة الوزارة" in u40
    assert "اشتقاقٌ لا قياس، ولا يُوسم منجَزاً" in u40 and "12 اختباراً" in u40


def test_0032_leaves_items_the_developer_moved():
    _item("U-20", "doing", 40)
    _item("U-40", "done", 100)
    assert _sync32.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="U-20").note == ""


def test_0032_creates_n044_once_as_derived_progress_and_never_overwrites():
    from datetime import date

    assert _sync32.add_new_items(RoadmapItem) == ["N-044"]
    assert _sync32.add_new_items(RoadmapItem) == []
    n44 = RoadmapItem.objects.get(code="N-044")
    assert (n44.lane, n44.src, n44.status, n44.progress, n44.pr) == (
        "backend",
        "NEW",
        "doing",
        67,
        "#611",
    )
    assert (n44.start_date, n44.end_date) == (date(2026, 9, 25), date(2026, 9, 26))
    assert "فجرَ 09-26" in n44.date_basis and len(n44.date_basis) <= 120
    assert "لم يُقَس تشغيلُها الحيّ" in n44.note and "اشتقاقٌ لا قياس" in n44.note
    assert "بلا إشعارٍ للمعلّم عند الانتهاء" in n44.note and n44.sort_order == 735
    RoadmapItem.objects.filter(code="N-044").update(title="عنوانٌ حرّره المطوّر")
    assert _sync32.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-044").title == "عنوانٌ حرّره المطوّر"


def test_0032_appends_the_lay08_note_once_without_touching_status_or_progress():
    _item("LAY-08", "todo", 0)
    assert _sync32.sync_notes(RoadmapItem) == ["LAY-08"]
    assert _sync32.sync_notes(RoadmapItem) == []
    lay08 = RoadmapItem.objects.get(code="LAY-08")
    assert (lay08.status, lay08.progress) == ("todo", 0)
    assert "17 عرضاً (641…1280)" in lay08.note and "لم يُعاين بصريّاً على الإنتاج" in lay08.note
    assert "1025–1028 مع فرض nowrap = 0" in lay08.note


def test_0032_moves_rep18_and_u19_to_doing_with_the_owners_derived_progress_and_keeps_them_open():
    _item("REP-18", "todo", 0)
    _item("U-19", "todo", 0)
    assert _sync32.sync(RoadmapItem) == ["REP-18", "U-19"]
    assert _sync32.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["REP-18"].status, by["REP-18"].progress, by["REP-18"].pr) == ("doing", 75, "#618")
    assert (by["U-19"].status, by["U-19"].progress, by["U-19"].pr) == ("doing", 33, "#618")
    rep18 = by["REP-18"].note
    assert "لا يُغلق قبل التحقّق" in rep18 and "8111 ناجحاً" in rep18 and "86.99%" in rep18
    assert "**لم يُقَس بعد**" in rep18 and "الأحد 09-27" in rep18 and "#422" in rep18
    assert "3 من 4 معايير — اقتراحُ صاحبه (8204) لا قياس" in rep18
    u19 = by["U-19"].note
    assert "railway-predeploy.sh" in u19 and "ولا يُغلق البند" in u19 and "1 من 3" in u19


def test_0032_leaves_rep18_and_u19_the_developer_moved():
    _item("REP-18", "doing", 40)
    _item("U-19", "done", 100)
    assert _sync32.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-18").progress == 40


def test_0032_notes_a_decided_decision_only():
    RoadmapDecision.objects.create(
        code="D-23", title="شريط", status="decided", recommendation="التوصية"
    )
    assert _sync32.sync_decision_notes(RoadmapDecision) == ["D-23"]
    assert _sync32.sync_decision_notes(RoadmapDecision) == []
    d23 = RoadmapDecision.objects.get(code="D-23")
    assert d23.status == "decided" and "نُفِّذ بـ#610" in d23.recommendation
    RoadmapDecision.objects.filter(code="D-23").update(status="open", recommendation="")
    assert _sync32.sync_decision_notes(RoadmapDecision) == []


def test_0032_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync32.forwards(_Apps32, None)
    assert RoadmapItem.objects.count() == 0
    _item("U-20", "todo", 0)
    _item("U-40", "todo", 0)
    _item("REP-18", "todo", 0)
    RoadmapDecision.objects.create(code="D-23", title="شريط", status="decided")
    _sync32.forwards(_Apps32, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "gate", "note", "sort_order"
            )
        ) + list(
            RoadmapDecision.objects.order_by("code").values_list("code", "status", "recommendation")
        )

    first = snapshot()
    _sync32.forwards(_Apps32, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code="N-044").count() == 1


def test_0032_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0032_sync_items_2026_09_25j").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "بالبصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0033: ما نُشر على main@4e27672 (#624 #623 #615) وبندُ إصلاح الإشعار N-045 (#628) ──

_sync33 = importlib.import_module("roadmap.migrations.0033_sync_items_2026_09_25k")


class _Apps33:
    @staticmethod
    def get_model(_app, name):
        return RoadmapItem


def test_0033_closes_own30_and_adds_the_615_token_to_the_already_done_own21():
    _item("OWN-30", "todo", 0, gate="owner")
    _item("OWN-21", "done", 100, pr="#508 #541 #551 #570")
    assert _sync33.sync(RoadmapItem) == ["OWN-30", "OWN-21"]
    assert _sync33.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["OWN-30"].status, by["OWN-30"].progress, by["OWN-30"].pr, by["OWN-30"].gate) == (
        "done",
        100,
        "#624",
        "",
    )
    assert (by["OWN-21"].status, by["OWN-21"].progress, by["OWN-21"].pr) == (
        "done",
        100,
        "#508 #541 #551 #570 #615",
    )


def test_0033_moves_n042_to_83_percent_with_the_worker_verification_and_sentry_reading_and_keeps_it_open():
    _item("N-042", "doing", 0)
    assert _sync33.sync(RoadmapItem) == ["N-042"]
    assert _sync33.sync(RoadmapItem) == []
    n42 = RoadmapItem.objects.get(code="N-042")
    assert (n42.status, n42.progress, n42.pr) == ("doing", 83, "#626")
    assert "270 ملفّاً ساكناً" in n42.note and "staticfiles.json" in n42.note
    assert "RENDER" not in n42.note and "بوضعَي الشاشة وPDF" in n42.note
    assert "لم يُتحقَّق بعد" in n42.note and "تصديرُ schedule.pdf A3" in n42.note
    assert "قُرئ Sentry بعد النشر" in n42.note and "نافذةٌ قصيرةٌ" in n42.note
    assert "خمسُ خطواتٍ من ستّ" in n42.note
    assert "اشتقاقٌ لا قياس" in n42.note and "خارجَ نطاق الإصلاح" in n42.note


def test_0033_leaves_an_n042_the_developer_moved():
    _item("N-042", "done", 100)
    assert _sync33.sync(RoadmapItem) == []


def test_0033_records_the_measurements_and_what_was_not_verified():
    _item("OWN-30", "todo", 0)
    _item("OWN-21", "done", 100)
    _sync33.sync(RoadmapItem)
    own30 = RoadmapItem.objects.get(code="OWN-30").note
    assert "requirements-mypy.txt" in own30 and "1,735 خطأً في 160 ملفّاً" in own30
    assert "لم يُتحقَّق:" in own30 and "خضرةُ بوّابة الجودة على main" in own30
    assert "موعدُه (10-02) لم يُعدَّل" in own30
    own21 = RoadmapItem.objects.get(code="OWN-21").note
    assert "382 صفحةً على 375px" in own21 and "116 هدفَ لمسٍ" in own21 and "26 عقدةَ axe" in own21
    assert "ADMIN_SWEEP=1" in own21 and "لا الإنتاج" in own21
    assert "ينتظر معاينةَ المالك البصريّةَ على الإنتاج" in own21


def test_0033_leaves_items_the_developer_moved():
    _item("OWN-30", "doing", 40)
    _item("OWN-21", "doing", 60)
    assert _sync33.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="OWN-30").note == ""


def test_0033_never_overflows_the_pr_field_limit():
    crowded = " ".join(f"#{n}" for n in range(500, 513))
    _item("OWN-21", "done", 100, pr=crowded)
    assert _sync33.sync(RoadmapItem) == ["OWN-21"]
    assert RoadmapItem.objects.get(code="OWN-21").pr == crowded


def test_0033_registers_the_notification_fix_as_n045_in_the_frontend_lane_and_keeps_it_open():
    from datetime import date

    assert _sync33.add_new_items(RoadmapItem) == ["N-045"]
    assert _sync33.add_new_items(RoadmapItem) == []
    n45 = RoadmapItem.objects.get(code="N-045")
    assert (n45.lane, n45.src, n45.status, n45.progress, n45.pr) == (
        "frontend",
        "NEW",
        "doing",
        50,
        "#628",
    )
    assert (n45.start_date, n45.end_date) == (date(2026, 9, 25), date(2026, 9, 26))
    assert len(n45.date_basis) <= 120 and n45.sort_order == 736 and n45.effort == 0.5
    assert "بلاغُ المالك" in n45.note and "truncatechars:160" in n45.note
    assert "لا يُغلق قبل نشره ومعاينتِه" in n45.note and "اشتقاقٌ لا قياس" in n45.note
    assert "لم يُتحقَّق:" in n45.note and "جهاز لمسٍ حقيقيّ" in n45.note
    assert "خارجَ النطاق ولم يُعالَج" in n45.note and "100 حرف" in n45.note
    assert "لا قصَّ بالحرف ولا بالأسطر" in n45.criterion and "حارسٌ يمنع عودةَ القصّ" in n45.criterion


def test_0033_does_not_overwrite_an_existing_n045():
    _item("N-045", "done", 100, title="أنشأه المطوّر يدوياً")
    assert _sync33.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-045").title == "أنشأه المطوّر يدوياً"


def test_0033_appends_the_rep07b_note_once_without_names_or_counts():
    _item("REP-07", "done", 100)
    assert _sync33.sync_notes(RoadmapItem) == ["REP-07"]
    assert _sync33.sync_notes(RoadmapItem) == []
    rep07 = RoadmapItem.objects.get(code="REP-07")
    assert (rep07.status, rep07.progress) == ("done", 100)
    assert "REP-07b (#623)" in rep07.note and "لا اسمَ كاملاً باقياً" in rep07.note
    assert "لا يُعلن إغلاقُه قبل خضرة CI على main" in rep07.note and "خارجَ معيار REP-07" in rep07.note
    assert "1,720" not in rep07.note


def test_0033_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync33.forwards(_Apps33, None)
    assert RoadmapItem.objects.count() == 0
    _item("OWN-30", "todo", 0)
    _item("OWN-21", "done", 100)
    _item("REP-07", "done", 100)
    _sync33.forwards(_Apps33, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "gate", "note", "sort_order"
            )
        )

    first = snapshot()
    _sync33.forwards(_Apps33, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code="N-045").count() == 1


def test_0033_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0033_sync_items_2026_09_25k").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "بالبصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0034: ما نُشر على main@86335dd (#628 #632 #634 #636) ──

_sync34 = importlib.import_module("roadmap.migrations.0034_sync_items_2026_09_25l")


class _Apps34:
    @staticmethod
    def get_model(_app, name):
        return RoadmapItem


def test_0034_moves_n045_to_83_and_rep17_to_50_only_from_their_expected_states():
    _item("N-045", "doing", 50, pr="#628")
    _item("REP-17", "todo", 0)
    assert _sync34.sync(RoadmapItem) == ["N-045", "REP-17"]
    assert _sync34.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-045"].status, by["N-045"].progress, by["N-045"].pr) == ("doing", 83, "#628")
    assert (by["REP-17"].status, by["REP-17"].progress, by["REP-17"].pr) == ("doing", 50, "#636")


def test_0034_records_the_measurements_and_never_closes_the_two_items():
    _item("N-045", "doing", 50, pr="#628")
    _item("REP-17", "todo", 0)
    _sync34.sync(RoadmapItem)
    n45 = RoadmapItem.objects.get(code="N-045").note
    assert "#628 اندمج (fe9a42fa) ونُشر ضمن main@86335dd" in n45 and "لم يُتحقَّق:" in n45
    assert "خمسُ خطواتٍ من ستّ" in n45 and "ولا يُغلق قبل معاينته" in n45
    rep17 = RoadmapItem.objects.get(code="REP-17").note
    assert "الشطرُ (أ) منجزٌ ومنشور (#636" in rep17 and "post-deploy-canary.yml" in rep17
    assert "الكنارُ نجح أوّلَ تشغيلٍ تلقائيّاً" in rep17 and "16 اختباراً" in rep17
    assert "الشطرُ (ب)" in rep17 and "فلا يُغلق البند" in rep17 and "RK8 لا يتغيّر" in rep17
    assert "اقتراحُ صاحبه" in rep17 and "لا قياس" in rep17


def test_0034_leaves_items_the_developer_moved():
    _item("N-045", "done", 100)
    _item("REP-17", "doing", 20)
    assert _sync34.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-17").progress == 20


def test_0034_creates_n046_and_n047_once_with_derived_progress_and_never_overwrites():
    from datetime import date

    assert _sync34.add_new_items(RoadmapItem) == ["N-046", "N-047"]
    assert _sync34.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    n46, n47 = by["N-046"], by["N-047"]
    assert (n46.lane, n46.src, n46.status, n46.progress, n46.pr) == (
        "ops",
        "NEW",
        "doing",
        50,
        "#634",
    )
    assert (n47.lane, n47.src, n47.status, n47.progress, n47.pr) == (
        "backend",
        "NEW",
        "doing",
        50,
        "#632",
    )
    assert n46.start_date == date(2026, 9, 25) and n46.end_date is None
    assert "نقلٌ لم يؤكّده المالكُ لجلسة الخارطة مباشرةً" in n46.note
    assert (
        "2,313 ← 899 ميغا (−61%)" in n46.note
        and "لا بياناتٍ شخصيّةً من الإنتاج إلى الجهاز" in n46.note
    )
    assert "اشتقاقٌ لا قياس" in n46.note and n46.sort_order == 737
    assert "for_pdf" in n47.note and "لم يُقَس:" in n47.note and "#641" in n47.note
    assert "الرؤيةُ ستظهر مرّتين على الورق" in n47.note and "LAY-09" in n47.note
    assert "ولا يُغلق قبل معاينة المالك" in n47.note and n47.sort_order == 738
    for item in (n46, n47):
        assert len(item.date_basis) <= 120 and item.note.startswith("[2026-09-25]")


def test_0034_does_not_overwrite_an_existing_new_item():
    _item("N-047", "done", 100, title="أنشأه المطوّر يدوياً")
    assert _sync34.add_new_items(RoadmapItem) == ["N-046"]
    assert RoadmapItem.objects.get(code="N-047").title == "أنشأه المطوّر يدوياً"


def test_0034_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync34.forwards(_Apps34, None)
    assert RoadmapItem.objects.count() == 0
    _item("N-045", "doing", 50, pr="#628")
    _item("REP-17", "todo", 0)
    _sync34.forwards(_Apps34, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note", "sort_order"
            )
        )

    first = snapshot()
    _sync34.forwards(_Apps34, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["N-046", "N-047"]).count() == 2


def test_0034_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0034_sync_items_2026_09_25l").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "بالبصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0035: عائلتا QCC وPUL وبندا LAY-09/10 وما نُشر بعد 0034 وتعريفاتُ مؤشّرات ──

_sync35 = importlib.import_module("roadmap.migrations.0035_families_and_published_2026_09_25")


class _Apps35:
    @staticmethod
    def get_model(_app, name):
        return RoadmapKpi if name == "RoadmapKpi" else RoadmapItem


def test_0035_closes_vi02_vi19_vi03_and_moves_n046_only_from_their_expected_states():
    for code in ("VI-02", "VI-19", "VI-03"):
        _item(code, "todo", 0, gate="owner")
    _item("N-046", "doing", 50, pr="#634")
    assert _sync35.sync(RoadmapItem) == ["VI-02", "VI-19", "VI-03", "N-046"]
    assert _sync35.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert [(by[c].status, by[c].progress, by[c].pr) for c in ("VI-02", "VI-19", "VI-03")] == [
        ("done", 100, "#627"),
        ("done", 100, "#627"),
        ("done", 100, "#633"),
    ]
    assert (by["N-046"].status, by["N-046"].progress, by["N-046"].pr) == ("doing", 67, "#634 #639")
    assert all(by[c].gate == "" for c in ("VI-02", "VI-19", "VI-03"))


def test_0035_records_the_measurements_and_the_unverified_parts():
    for code in ("VI-02", "VI-19", "VI-03"):
        _item(code, "todo", 0)
    _item("N-046", "doing", 50)
    _sync35.sync(RoadmapItem)
    notes = {i.code: i.note for i in RoadmapItem.objects.all()}
    assert (
        "5 ← 0" in notes["VI-02"] and "224 خليّة" in notes["VI-02"] and "لم يُتحقَّق:" in notes["VI-02"]
    )
    assert "−958" in notes["VI-02"] and "−672" in notes["VI-02"]
    assert (
        "758,748 بايتاً" in notes["VI-19"]
        and "Tajawal" in notes["VI-19"]
        and "لم يُتحقَّق:" in notes["VI-19"]
    )
    assert "(أ) مُسقَط بالقياس بموافقة المالك" in notes["VI-03"] and "±8ms" in notes["VI-03"]
    assert "159 صنفاً معرَّفاً" in notes["VI-03"] and "129 مستعمَلةٌ" in notes["VI-03"]
    assert "غيرُ منشورٍ عند الكتابة" in notes["VI-03"]
    assert "#639 اندمج" in notes["N-046"] and "اشتقاقٌ لا قياس" in notes["N-046"]


def test_0035_leaves_items_the_developer_moved():
    _item("VI-02", "doing", 30)
    _item("VI-03", "done", 100)
    _item("N-046", "doing", 80)
    assert _sync35.sync(RoadmapItem) == []


def test_0035_appends_the_rep17_canary_note_once():
    _item("REP-17", "doing", 50)
    assert _sync35.sync_notes(RoadmapItem) == ["REP-17"]
    assert _sync35.sync_notes(RoadmapItem) == []
    rep17 = RoadmapItem.objects.get(code="REP-17")
    assert (rep17.status, rep17.progress) == ("doing", 50)
    assert "من المحاولة 1 من 18" in rep17.note and "لا إنذارَ كاذب" in rep17.note
    assert "ويبقى (ب) بعد U-34" in rep17.note


def test_0035_registers_the_qcc_family_under_ops_with_qcc01_started_by_the_owners_order():
    created = _sync35.add_new_items(RoadmapItem)
    assert [c for c in created if c.startswith("QCC-")] == [f"QCC-0{n}" for n in range(1, 7)]
    by = {i.code: i for i in RoadmapItem.objects.filter(code__startswith="QCC-")}
    assert all(
        (i.lane, i.src, i.start_date, i.end_date) == ("ops", "QCC", None, None) for i in by.values()
    )
    assert (by["QCC-01"].status, by["QCC-01"].progress) == ("doing", 0)
    assert all(by[c].status == "todo" for c in ("QCC-02", "QCC-03", "QCC-04", "QCC-05", "QCC-06"))
    assert "يبدأ الآن" in by["QCC-01"].note and "مؤكَّدٌ لجلسة الخارطة مباشرةً" in by["QCC-01"].note
    assert "لا نشرَ ولا دمجَ ولا كتابةَ إنتاجٍ آليّة" in by["QCC-01"].note
    assert "/admin/command-center/" in by["QCC-01"].title and "403" in by["QCC-01"].criterion
    assert (by["QCC-04"].gate, by["QCC-05"].gate) == ("owner", "owner")
    assert by["QCC-04"].deps == "QCC-01" and by["QCC-05"].deps == "QCC-02، QCC-03"
    assert "سلسلةُ CI عند مسار الجودة" in by["QCC-04"].note
    assert (
        "وضعُ ظلٍّ أسبوعاً" in by["QCC-05"].criterion and "InAppNotification" in by["QCC-05"].criterion
    )


def test_0035_registers_the_pul_family_and_lay09_lay10_as_open_undated_items():
    created = _sync35.add_new_items(RoadmapItem)
    assert [c for c in created if c.startswith("PUL-")] == [f"PUL-0{n}" for n in range(1, 6)]
    assert "LAY-09" in created and "LAY-10" in created
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert all(
        (by[f"PUL-0{n}"].lane, by[f"PUL-0{n}"].status) == ("product", "todo") for n in range(1, 6)
    )
    assert all(by[c].start_date is None and by[c].end_date is None for c in by)
    assert by["PUL-01"].gate == "owner" and "الخميس 2026-10-01" in by["PUL-01"].note
    assert "لا شيفرةَ قبله ولا نصَّ مستخدمٍ حقيقيّاً" in by["PUL-01"].note
    assert by["PUL-02"].deps == "PUL-01" and "عشرةَ قوالب لوحاتٍ" in by["PUL-02"].note
    assert "PU1..PU5" in by["PUL-05"].title
    assert (by["LAY-09"].lane, by["LAY-09"].status, by["LAY-09"].deps) == (
        "frontend",
        "todo",
        "LAY-02، VI-41",
    )
    assert "≈948–952px" in by["LAY-09"].note and "1029px" in by["LAY-09"].criterion
    assert (by["LAY-10"].lane, by["LAY-10"].status, by["LAY-10"].deps) == (
        "frontend",
        "todo",
        "LAY-09",
    )
    assert "الطباعةُ لا تتغيّر" in by["LAY-10"].note and "postMessage" in by["LAY-10"].criterion
    assert "لا نشرَ قبل استقرار الأحد" in by["LAY-10"].date_basis
    orders = [i.sort_order for i in by.values()]
    assert sorted(orders) == list(range(739, 753))
    assert all(len(i.date_basis) <= 120 for i in by.values())


def test_0035_registers_n048_the_academic_menu_link_by_the_owners_request_as_started_not_done():
    _sync35.add_new_items(RoadmapItem)
    n48 = RoadmapItem.objects.get(code="N-048")
    assert (n48.lane, n48.src, n48.status, n48.progress, n48.sort_order) == (
        "frontend",
        "NEW",
        "doing",
        0,
        752,
    )
    assert n48.effort == 0.2 and n48.start_date is None and n48.end_date is None
    assert "بطلب المالك المباشر" in n48.note and "لم يُنفَّذ بعد" in n48.note
    assert "weekly_schedule" in n48.note and "صافي CSS = 0" in n48.criterion
    assert "الجدولة الذكية" in n48.title and len(n48.date_basis) <= 120


def test_0035_moves_rep10_to_70_without_any_rk1_reading_and_keeps_it_open():
    _item("REP-10", "todo", 0)
    assert _sync35.sync(RoadmapItem) == ["REP-10"]
    rep10 = RoadmapItem.objects.get(code="REP-10")
    assert (rep10.status, rep10.progress, rep10.pr) == ("doing", 70, "#637")
    assert "لا قراءةَ رسميّةً لـRK1 بعدُ" in rep10.note and "سُحبت" in rep10.note
    assert "331" not in rep10.note and "RK1 = " not in rep10.note
    assert "RK2 وRK3 في مخرَج الأداة مرشِّحاتٌ لا قراءاتٌ رسميّة" in rep10.note
    assert "اقتراحُ صاحبه (أمين المستودع) لا قياس" in rep10.note
    assert not [row for row in _sync35.KPI_UPDATES if row[0] == "RK1"]


def test_0035_moves_rep08_to_doing_without_a_percentage_and_without_branch_counts():
    _item("REP-08", "todo", 0)
    assert _sync35.sync(RoadmapItem) == ["REP-08"]
    rep08 = RoadmapItem.objects.get(code="REP-08")
    assert (rep08.status, rep08.progress) == ("doing", 0)
    assert "لا قراءةَ رسميّةً لـRK1 بعدُ" in rep08.note and "مهلة الـ48 ساعة" in rep08.note
    assert "فوُسم طرفاهما محلّيّاً فصارا محفوظَين — لا فقدان" in rep08.note
    assert "لا نسبةَ مقترحةً للتقدّم" in rep08.note
    for count in ("168", "331", "150", "129"):
        assert count not in rep08.note


def test_0035_moves_vi13_to_25_with_the_first_phase_only_and_keeps_vk25_uncounted():
    _item("VI-13", "todo", 0)
    assert _sync35.sync(RoadmapItem) == ["VI-13"]
    vi13 = RoadmapItem.objects.get(code="VI-13")
    assert (vi13.status, vi13.progress, vi13.pr) == ("doing", 25, "#638")
    assert "20 من 20 بفرق 0.0000%" in vi13.note and "16 من 20" in vi13.note
    assert "#646" in vi13.note and "V-K25 (0 ← 5) لا يُحتسب" in vi13.note
    assert "المرحلة 1 من 4 — اقتراحُ صاحبه لا قياس" in vi13.note


def test_0035_never_overwrites_an_existing_new_item():
    _item("QCC-01", "done", 100, title="أنشأه المطوّر يدوياً")
    created = _sync35.add_new_items(RoadmapItem)
    assert "QCC-01" not in created and len(created) == 13
    assert RoadmapItem.objects.get(code="QCC-01").title == "أنشأه المطوّر يدوياً"


def test_0035_records_vk12_at_zero_and_leaves_a_remeasured_kpi():
    from datetime import date

    _kpi(
        "V-K12",
        5.0,
        date(2026, 9, 21),
        source="لوحة الهويّة K12",
        history=[{"d": "2026-09-21", "v": 5}],
    )
    assert _sync35.sync_kpis(RoadmapKpi) == ["V-K12"]
    assert _sync35.sync_kpis(RoadmapKpi) == []
    vk12 = RoadmapKpi.objects.get(code="V-K12")
    assert (vk12.current, vk12.measured_at) == (0.0, date(2026, 9, 25))
    assert vk12.history == [{"d": "2026-09-21", "v": 5}, {"d": "2026-09-25", "v": 0.0}]
    assert "tests/test_identity_roles.py" in vk12.source
    RoadmapKpi.objects.filter(code="V-K12").update(current=3.0, measured_at=date(2026, 9, 23))
    assert _sync35.sync_kpis(RoadmapKpi) == []


def test_0035_drops_vk21_by_marking_it_but_keeps_its_history_and_name_guard():
    from datetime import date

    _named_kpi(
        "V-K21",
        "سلاسل @import في رأس base.html",
        1.0,
        date(2026, 9, 21),
        source="لوحة الهويّة K21",
        history=[{"d": "2026-09-21", "v": 1}],
    )
    assert _sync35.drop_kpis(RoadmapKpi) == ["V-K21"]
    assert _sync35.drop_kpis(RoadmapKpi) == []
    vk21 = RoadmapKpi.objects.get(code="V-K21")
    assert vk21.name.startswith("مُسقَط بقرار المالك") and vk21.history == [
        {"d": "2026-09-21", "v": 1}
    ]
    assert "±8ms" in vk21.source and vk21.current == 1.0
    RoadmapKpi.objects.filter(code="V-K21").delete()
    _named_kpi("V-K21", "اسمٌ حرّره المطوّر", 1.0, date(2026, 9, 21))
    assert _sync35.drop_kpis(RoadmapKpi) == []


def test_0035_redefines_vk16_keeping_the_prior_definition_and_history_in_extra():
    from datetime import date

    old_history = [{"d": "2026-09-21", "v": 253}, {"d": "2026-09-21 بعد #423", "v": 250}]
    _named_kpi(
        "V-K16",
        "أصناف Tailwind في القوالب",
        250.0,
        date(2026, 9, 21),
        source="لوحة الهويّة K16",
        history=old_history,
        extra={"dim": "arch"},
        target=100.0,
    )
    assert _sync35.redefine_kpis(RoadmapKpi) == ["V-K16"]
    assert _sync35.redefine_kpis(RoadmapKpi) == []
    vk16 = RoadmapKpi.objects.get(code="V-K16")
    assert vk16.name.startswith("أصنافُ Tailwind المعرَّفةُ في tailwind.min.css")
    assert (vk16.baseline, vk16.current, vk16.target) == (159.0, 159.0, 0.0)
    assert vk16.history == [{"d": "2026-09-25", "v": 159.0}] and vk16.measured_at == date(
        2026, 9, 25
    )
    assert vk16.extra["dim"] == "arch"
    assert vk16.extra["prior_definition"] == {
        "name": "أصناف Tailwind في القوالب",
        "baseline": 250.0,
        "target": 100.0,
        "history": old_history,
    }
    assert "129 مستعمَلة" in vk16.source and "تعريفٌ جديدٌ بموافقة المالك" in vk16.source
    assert len(vk16.source) <= 255 and vk16.target_text.startswith("0 بعد VI-12")


def test_0035_leaves_a_remeasured_or_renamed_vk16():
    from datetime import date

    _named_kpi("V-K16", "أصناف Tailwind في القوالب", 240.0, date(2026, 9, 24))
    assert _sync35.redefine_kpis(RoadmapKpi) == []


def test_0035_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    from datetime import date

    _sync35.forwards(_Apps35, None)
    assert RoadmapKpi.objects.count() == 0 and RoadmapItem.objects.count() == 0
    _item("VI-02", "todo", 0)
    _item("REP-17", "doing", 50)
    _kpi("V-K12", 5.0, date(2026, 9, 21))
    _sync35.forwards(_Apps35, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note", "sort_order"
            )
        ) + list(
            RoadmapKpi.objects.order_by("code").values_list("code", "name", "current", "history")
        )

    first = snapshot()
    _sync35.forwards(_Apps35, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__startswith="QCC-").count() == 6
    assert RoadmapItem.objects.filter(code__startswith="PUL-").count() == 5


def test_0035_new_item_codes_and_orders_do_not_collide_with_any_earlier_block():
    codes = [row[0] for row in _sync35.NEW_ITEMS]
    orders = [row[-1] for row in _sync35.NEW_ITEMS]
    assert len(set(codes)) == len(codes) == 14 and len(set(orders)) == len(orders)
    assert min(orders) == 739 and max(orders) == 752


def test_0035_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec(
        "roadmap.migrations.0035_families_and_published_2026_09_25"
    ).origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "بالبصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0036: ما اندمج بعد 0035 + D-26 وDBT-57 بتأكيد المالك ──

_sync36 = importlib.import_module("roadmap.migrations.0036_sync_items_2026_09_26")


class _Apps36:
    @staticmethod
    def get_model(_app, name):
        return {
            "RoadmapItem": RoadmapItem,
            "RoadmapKpi": RoadmapKpi,
            "RoadmapDecision": RoadmapDecision,
        }[name]


def _seed36():
    from datetime import date

    _item("Q-06", "todo", 0, gate="owner")
    _item("DBT-46", "todo", 0)
    _item("REP-08", "doing", 0, gate="owner")
    _item("REP-09", "todo", 0, gate="owner")
    _item("REP-10", "doing", 70, pr="#637")
    _item("REP-11", "todo", 0)
    _item("N-047", "doing", 50, pr="#632 #641")
    _item("N-048", "doing", 0)
    _item("LAY-03", "doing", 50, pr="#532 #539 #543 #567 #585 #586")
    _item("LAY-10", "todo", 0)
    return date


def test_0036_moves_each_item_only_from_its_expected_state_and_is_idempotent():
    _seed36()
    expected = [
        "Q-06",
        "DBT-46",
        "REP-08",
        "REP-09",
        "REP-10",
        "REP-11",
        "N-047",
        "N-048",
        "LAY-03",
        "LAY-10",
    ]
    assert _sync36.sync(RoadmapItem) == expected
    assert _sync36.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["Q-06"].status, by["Q-06"].progress, by["Q-06"].pr, by["Q-06"].gate) == (
        "done",
        100,
        "#643",
        "",
    )
    assert (by["DBT-46"].status, by["DBT-46"].progress, by["DBT-46"].pr) == ("done", 100, "#645")
    assert (by["REP-08"].status, by["REP-08"].progress) == ("doing", 60)
    assert (by["REP-09"].status, by["REP-09"].progress, by["REP-09"].gate) == ("doing", 15, "owner")
    assert (by["REP-10"].progress, by["REP-10"].pr) == (75, "#637 #640 #644")
    assert (by["REP-11"].status, by["REP-11"].progress, by["REP-11"].pr) == ("done", 100, "#650")
    assert (by["N-047"].status, by["N-047"].progress, by["N-047"].pr) == (
        "doing",
        50,
        "#632 #641 #657",
    )
    assert (by["N-048"].status, by["N-048"].progress, by["N-048"].pr) == ("doing", 50, "#652")
    assert by["LAY-03"].pr.endswith("#651") and by["LAY-03"].progress == 50
    assert (by["LAY-10"].status, by["LAY-10"].progress, by["LAY-10"].pr) == ("doing", 50, "")


def test_0036_leaves_items_the_developer_moved():
    _seed36()
    RoadmapItem.objects.filter(code="Q-06").update(status="doing", progress=40)
    RoadmapItem.objects.filter(code="REP-10").update(progress=80)
    RoadmapItem.objects.filter(code="N-048").update(progress=20)
    changed = _sync36.sync(RoadmapItem)
    assert "Q-06" not in changed and "REP-10" not in changed and "N-048" not in changed
    assert RoadmapItem.objects.get(code="REP-10").progress == 80


def test_0036_q06_closes_with_the_chromium_only_caveat_and_never_claims_a_device_or_webkit():
    _seed36()
    _sync36.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="Q-06").note
    assert note.startswith("[2026-09-26]") or "\n[2026-09-26]" in note
    assert "65 من 66" in note and "60 كلّيّاً و46 جزئيّاً من 106" in note and "«123 456»" in note
    assert "tests/test_wcag22_mobile.py" in note and "16 اختباراً" in note
    assert "لم يُقَس ولا يُحسب مطابقةً" in note and "WebKit" in note and "Q-09" in note
    assert "بـChromium وحدَه" in note and "معاينةُ المالك" in note


def test_0036_dbt46_closes_with_the_measured_before_after_and_leaves_the_owner_preview_open():
    _seed36()
    _sync36.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="DBT-46").note
    assert "9/9/8/6/5 ← 0" in note and "−387" in note and "13 عرضاً" in note
    assert "لم يُتحقَّق:" in note and "معاينةُ المالك" in note


def test_0036_rep_notes_state_proposals_as_proposals_and_carry_no_branch_counts():
    _seed36()
    _sync36.sync(RoadmapItem)
    by = {i.code: i.note for i in RoadmapItem.objects.all()}
    assert "اقتراحُ مسار الديون التقنية (صاحب المسار) لا قياس" in by["REP-08"]
    assert "لا قراءةَ رسميّةً لـRK1 بعدُ" in by["REP-08"]
    for banned in ("166", "273", "194", "322", "331", "168"):
        assert banned not in by["REP-08"], banned
    assert "فوُحِّدت على رقم مالك البند" in by["REP-09"] and "15%" in by["REP-09"]
    assert (
        "RK3 (أشجارٌ راكدة) = 0 مرشّحة" in by["REP-09"]
        and "لا قراءةٌ رسميّة فلم يُسجَّل في المؤشّر" in by["REP-09"]
        and "ولم يُوفَّق بعدُ" in by["REP-09"]
    )
    assert "تُعاد الأدلّةُ قبل كلّ حذف" in by["REP-09"] and "`.env`" in by["REP-09"]
    assert "تُوحَّد النسبةُ على رقم مالك مسار البند" in by["REP-10"] and "ثلاثٌ من أربع" in by["REP-10"]
    assert "REP-11 منجز" in by["REP-11"] and "لم يُتحقَّق:" in by["REP-11"]
    assert "195" not in by["REP-11"] and "107" not in by["REP-11"]


def test_0036_n047_n048_lay03_lay10_never_close_and_state_what_was_not_verified():
    _seed36()
    _sync36.sync(RoadmapItem)
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert by["N-047"].status == "doing" and "37 اختباراً" in by["N-047"].note
    assert "113×13px" in by["N-047"].note and "لا يُغلق قبل معاينته" in by["N-047"].note
    assert by["N-048"].status == "doing" and "لم يصل بعدُ قياسُ المنفِّذ" in by["N-048"].note
    assert "اشتقاقٌ لا قياس" in by["N-048"].note
    assert "وحدةُ الأوّل لم تُدوَّن" in by["LAY-03"].note and "51 ← 43" in by["LAY-03"].note
    lay10 = by["LAY-10"].note
    assert "#656 مفتوحٌ لم يندمج" in lay10 and "لا يُنشر قبل استقرار الأحد 09-27" in lay10
    assert "+9.9KB" in lay10 and "24.6KB" in lay10 and "تقريبيّة" in lay10 and "لم يُقَس:" in lay10
    assert "#656" not in by["LAY-10"].pr


def test_0036_appends_the_vi13_own30_and_dbt01_notes_once_without_touching_state():
    _item("VI-13", "doing", 25)
    _item("OWN-30", "done", 100)
    _item("DBT-01", "todo", 0)
    assert _sync36.sync_notes(RoadmapItem) == ["VI-13", "OWN-30", "DBT-01"]
    assert _sync36.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["VI-13"].status, by["VI-13"].progress) == ("doing", 25)
    assert (by["OWN-30"].status, by["OWN-30"].progress) == ("done", 100)
    assert "V-K25 (0 ← 5) لا يُحتسب" in by["VI-13"].note
    assert "لم يُتحقَّق:" in by["OWN-30"].note and "DBT-16" in by["OWN-30"].note
    dbt01 = by["DBT-01"].note
    assert (
        "D-26 حُسم" in dbt01
        and "تغييرُ نطاق" in dbt01
        and "1,329 خطأً في 123 ملفّاً" in dbt01
        and "ولا يُسجَّل PK6 قبل اندماج #660" in dbt01
    )
    assert (by["DBT-01"].status, by["DBT-01"].progress) == ("todo", 0)


def test_0036_corrects_the_n046_phrase_only_when_it_is_still_there_and_never_twice():
    old = _sync36.CORRECTIONS[0][1]
    _item("N-046", "doing", 67, note=f"[2026-09-25] القرارُ ({old}): (1) يتبع main")
    assert _sync36.correct_notes(RoadmapItem) == ["N-046"]
    assert _sync36.correct_notes(RoadmapItem) == []
    note = RoadmapItem.objects.get(code="N-046").note
    assert "**أكّده المالكُ لجلسة الخارطة مباشرةً (2026-09-25 مساءً)**" in note
    assert "**تصحيحٌ لعبارة 0034:**" in note
    assert (
        RoadmapItem.objects.get(code="N-046").status,
        RoadmapItem.objects.get(code="N-046").progress,
    ) == ("doing", 67)


def test_0036_leaves_an_n046_note_that_no_longer_has_the_phrase():
    _item("N-046", "doing", 67, note="كتبه المطوّر بيده")
    assert _sync36.correct_notes(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-046").note == "كتبه المطوّر بيده"


def test_0036_creates_dbt57_once_as_todo_under_debt_and_never_overwrites():
    from datetime import date

    assert _sync36.add_new_items(RoadmapItem) == ["DBT-57", "N-049"]
    assert _sync36.add_new_items(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="DBT-57")
    assert (item.lane, item.src, item.status, item.progress, item.deps) == (
        "debt",
        "DBT",
        "todo",
        0,
        "DBT-01",
    )
    assert item.start_date == item.end_date == date(2026, 10, 9) and item.sort_order == 753
    assert "أكّده المالكُ لجلسة الخارطة" in item.date_basis and len(item.date_basis) <= 120
    assert "اقتراحٌ لا قياسٌ لي" in item.note and "الجهدُ غيرُ مقدَّر" in item.note
    assert item.note.startswith("[2026-09-26]") and item.pr == "" and item.gate == ""
    RoadmapItem.objects.filter(code="DBT-57").delete()
    _item("DBT-57", "doing", 10, title="أنشأه المطوّر يدوياً")
    assert _sync36.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="DBT-57").title == "أنشأه المطوّر يدوياً"


def test_0036_records_d26_as_decided_by_the_owner_once_and_never_overwrites():
    from datetime import date

    assert _sync36.add_decisions(RoadmapDecision) == ["D-26"]
    assert _sync36.add_decisions(RoadmapDecision) == []
    d26 = RoadmapDecision.objects.get(code="D-26")
    assert (d26.status, d26.decider, d26.decision_date, d26.sort_order) == (
        "decided",
        "المالك",
        date(2026, 9, 25),
        140,
    )
    assert "DBT-01" in d26.blocks and "انخفاضُ PK6 بعده تغييرُ نطاقٍ لا تقدّم" in d26.recommendation
    assert "بقياسٍ في بيئة CI لا بتقدير" in d26.recommendation and "1,396" not in d26.recommendation
    RoadmapDecision.objects.filter(code="D-26").update(status="open")
    assert _sync36.add_decisions(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="D-26").status == "open"


def test_0036_d26_order_follows_d25_and_the_new_item_order_follows_n048():
    assert _sync36.NEW_DECISIONS[0][-1] == 140
    assert [row[-1] for row in _sync36.NEW_ITEMS] == [753, 754]


def _named36(code, name, current, measured_at, **kw):
    return RoadmapKpi.objects.create(
        code=code, lane="mobile", name=name, current=current, measured_at=measured_at, **kw
    )


def test_0036_records_mk23_pk28_and_rk3_with_the_chromium_only_note_and_leaves_remeasured():
    from datetime import date

    _named36(
        "MK23",
        "معاييرُ WCAG 2.2",
        None,
        None,
        source="خطّة الجوال K23 — مراجعةٌ موثَّقة (Q-06)",
        text_mode=True,
    )
    _named36(
        "PK28",
        "معايير WCAG 2.2 من 5",
        0.0,
        None,
        baseline=0.0,
        source="خطة الجوال K23",
        why="لم تُجرَ بعد",
        history=[{"d": "2026-09-21", "v": 0}],
    )
    _named36(
        "RK3",
        "أشجارٌ راكدة",
        8.0,
        date(2026, 9, 25),
        baseline=8.0,
        source="git worktree list",
        history=[{"d": "2026-09-25", "v": 8.0}],
    )
    assert _sync36.sync_kpis(RoadmapKpi) == ["MK23", "PK28"]
    assert _sync36.sync_kpis(RoadmapKpi) == []
    by = {k.code: k for k in RoadmapKpi.objects.all()}
    assert (by["MK23"].current, by["MK23"].measured_at) == (5.0, date(2026, 9, 25))
    assert "بـChromium وحدَه" in by["MK23"].source and "لا جهازٌ حقيقيّ" in by["MK23"].source
    assert by["PK28"].history == [{"d": "2026-09-21", "v": 0}, {"d": "2026-09-25", "v": 5.0}]
    assert by["PK28"].why == "" and "مرآة MK23" in by["PK28"].source
    assert by["RK3"].current == 8.0 and by["RK3"].history == [{"d": "2026-09-25", "v": 8.0}]
    assert not [row for row in _sync36.KPI_UPDATES if row[0] in ("RK3", "RK1", "RK2")]
    for kpi in by.values():
        assert len(kpi.source) <= 255


def test_0036_leaves_a_remeasured_kpi_and_a_source_that_would_overflow():
    _named36("MK23", "معاييرُ WCAG", 3.0, None, source="س")
    assert _sync36.sync_kpis(RoadmapKpi) == []
    RoadmapKpi.objects.filter(code="MK23").update(current=None, source="س" * 250)
    assert _sync36.sync_kpis(RoadmapKpi) == ["MK23"]
    assert RoadmapKpi.objects.get(code="MK23").source == "س" * 250
    assert RoadmapKpi.objects.get(code="MK23").current == 5.0


def test_0036_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    from datetime import date

    _sync36.forwards(_Apps36, None)
    assert RoadmapItem.objects.count() == 0 and RoadmapDecision.objects.count() == 0
    _seed36()
    _item("N-046", "doing", 67, note=f"({_sync36.CORRECTIONS[0][1]})")
    _named36("RK3", "أشجارٌ راكدة", 8.0, date(2026, 9, 25), source="س")
    _sync36.forwards(_Apps36, None)
    assert RoadmapKpi.objects.get(code="RK3").current == 8.0

    def snapshot():
        return (
            list(
                RoadmapItem.objects.order_by("code").values_list(
                    "code", "status", "progress", "pr", "note", "sort_order"
                )
            )
            + list(RoadmapKpi.objects.order_by("code").values_list("code", "current", "history"))
            + list(RoadmapDecision.objects.order_by("code").values_list("code", "status"))
        )

    first = snapshot()
    _sync36.forwards(_Apps36, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code="DBT-57").count() == 1
    assert RoadmapDecision.objects.filter(code="D-26").count() == 1


def test_0036_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0036_sync_items_2026_09_26").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "بالبصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)
    for count in ("166", "273", "194", "322", "331"):
        assert not re.search(rf"\b{count}\b", body), count


def test_0036_registers_n049_for_the_conduct_ladder_fix_as_done_with_the_open_md_follow_up_unowned():
    from datetime import date

    _sync36.add_new_items(RoadmapItem)
    item = RoadmapItem.objects.get(code="N-049")
    assert (item.lane, item.src, item.status, item.progress, item.pr) == (
        "product",
        "NEW",
        "done",
        100,
        "#658",
    )
    assert item.start_date == item.end_date == date(2026, 9, 26) and item.sort_order == 754
    assert len(item.date_basis) <= 120 and item.note.startswith("[2026-09-26]")
    assert "لم يُتحقَّق:" in item.note and "behavior/0020" in item.note
    assert "محجوبٌ بقرار المالك لا منجَز" in item.note and "ولا بندَ له قبل قرار المالك" in item.note
    assert "فشل اثنان بيئيّان" in item.note


# ── 0037: مراجعةُ البنود المتأخّرة بتأكيد المالك + إعادةُ تعريف DBT-11 وقراءاتُ Q-10 وVI-25 ──

_sync37 = importlib.import_module("roadmap.migrations.0037_sync_items_2026_09_26b")


class _Apps37:
    @staticmethod
    def get_model(_app, name):
        return {
            "RoadmapItem": RoadmapItem,
            "RoadmapKpi": RoadmapKpi,
            "RoadmapDecision": RoadmapDecision,
        }[name]


def _redef(code):
    return next(row for row in _sync37.REDEFINES if row[0] == code)


def _seed37():
    from datetime import date

    _item("DBT-14", "blocked", 0, start_date=date(2026, 9, 22), end_date=date(2026, 9, 24))
    _item("SCH-06", "doing", 80, pr="#548")
    _item(
        "OWN-02",
        "todo",
        0,
        gate="owner",
        start_date=date(2026, 9, 22),
        end_date=date(2026, 9, 23),
        date_basis="مقترَح",
    )
    _item("VI-25", "todo", 0, gate="owner")
    _item("Q-10", "todo", 0, criterion=_redef("Q-10")[3])
    _item("Q-11", "todo", 0, start_date=date(2026, 9, 23), end_date=date(2026, 9, 24))
    _item(
        "DBT-11",
        "todo",
        0,
        title=_redef("DBT-11")[1],
        criterion=_redef("DBT-11")[3],
        start_date=date(2026, 9, 22),
        end_date=date(2026, 9, 24),
        date_basis="مقترَح",
    )


def test_0037_redefines_dbt11_and_q10_only_while_title_and_criterion_are_as_last_snapshot():
    _seed37()
    assert _sync37.redefine_items(RoadmapItem) == ["DBT-11", "Q-10"]
    assert _sync37.redefine_items(RoadmapItem) == []
    dbt11 = RoadmapItem.objects.get(code="DBT-11")
    assert dbt11.title.startswith("بريدٌ لا يُسلَّم في غياب المزوّد لا يدخل إعادةً")
    assert (
        "D-27" in dbt11.criterion
        and "D-28" in dbt11.criterion
        and "وتُعاد بعد" not in dbt11.criterion
    )
    assert "**النصُّ القديم:**" in dbt11.note and "أسماء طلبة وأولياء" in dbt11.note
    assert "لا تسنده" in dbt11.note and "لم يُقَس:" in dbt11.note
    q10 = RoadmapItem.objects.get(code="Q-10")
    assert "زياراتِ الصفحات" in q10.criterion and q10.title == "عنوان"
    assert "أكثرُ الصفحات زيارةً جوّالاً" in q10.note


def test_0037_leaves_a_dbt11_the_developer_retitled_or_a_q10_with_an_edited_criterion():
    _seed37()
    RoadmapItem.objects.filter(code="DBT-11").update(title="عدّله المطوّر")
    RoadmapItem.objects.filter(code="Q-10").update(criterion="معيارٌ آخر")
    assert _sync37.redefine_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="DBT-11").title == "عدّله المطوّر"
    assert RoadmapItem.objects.get(code="Q-10").criterion == "معيارٌ آخر"


def test_0037_moves_each_item_only_from_its_expected_state_and_is_idempotent():
    from datetime import date

    _seed37()
    expected = ["DBT-14", "SCH-06", "OWN-02", "VI-25", "Q-10", "Q-11", "DBT-11"]
    assert _sync37.sync(RoadmapItem) == expected
    assert _sync37.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["DBT-14"].status, by["DBT-14"].progress) == ("done", 100)
    assert (by["SCH-06"].status, by["SCH-06"].progress, by["SCH-06"].pr) == ("deferred", 80, "#548")
    assert (by["OWN-02"].status, by["OWN-02"].progress, by["OWN-02"].gate) == (
        "deferred",
        0,
        "owner",
    )
    assert by["OWN-02"].start_date is None and by["OWN-02"].end_date is None
    assert (by["VI-25"].status, by["VI-25"].progress, by["VI-25"].pr, by["VI-25"].gate) == (
        "done",
        100,
        "#655",
        "",
    )
    assert (by["Q-10"].status, by["Q-10"].progress, by["Q-10"].pr) == ("done", 100, "")
    assert (by["Q-11"].status, by["Q-11"].progress) == ("doing", 0)
    assert (by["Q-11"].start_date, by["Q-11"].end_date) == (date(2026, 9, 26), date(2026, 9, 26))
    assert (by["DBT-11"].status, by["DBT-11"].progress, by["DBT-11"].pr) == ("doing", 33, "")
    assert (by["DBT-11"].start_date, by["DBT-11"].end_date) == (
        date(2026, 9, 26),
        date(2026, 9, 30),
    )
    for item in by.values():
        assert len(item.date_basis) <= 120 and len(item.pr) <= 64


def test_0037_leaves_items_and_dates_the_developer_moved():
    from datetime import date

    _seed37()
    RoadmapItem.objects.filter(code="DBT-14").update(status="todo")
    RoadmapItem.objects.filter(code="Q-11").update(end_date=date(2026, 9, 30))
    RoadmapItem.objects.filter(code="OWN-02").update(start_date=date(2026, 9, 27))
    changed = _sync37.sync(RoadmapItem)
    assert "DBT-14" not in changed and "Q-11" not in changed and "OWN-02" not in changed
    assert RoadmapItem.objects.get(code="Q-11").end_date == date(2026, 9, 30)
    assert RoadmapItem.objects.get(code="OWN-02").status == "todo"


def test_0037_dbt14_closes_on_the_sentry_reading_without_claiming_the_root_cause_or_resolving_sentry():
    _seed37()
    _sync37.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="DBT-14").note
    assert "2,308" in note and "79" in note and "06:17 إلى 09:46 UTC" in note
    assert "فالتكرارُ توقّف" in note and "لم يثبت السببُ الجذريّ" in note
    assert "لم تُحلّ القضيّتان في Sentry" in note and "js/actions.js" in note


def test_0037_sch06_is_deferred_on_the_owners_direct_confirmation_and_keeps_its_80():
    _seed37()
    _sync37.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="SCH-06").note
    assert "مؤجَّلٌ بتأكيد المالك المباشر" in note and "النسبةُ 80% تبقى" in note
    assert "غيرَ مؤكَّدٍ لجلسة الخارطة" in note


def test_0037_own02_is_deferred_with_no_date_and_never_a_production_write_from_the_roadmap():
    _seed37()
    _sync37.sync(RoadmapItem)
    item = RoadmapItem.objects.get(code="OWN-02")
    assert "بلا موعد" in item.note and "بيده" in item.note and "كتابةُ إنتاجٍ من الخارطة" in item.note
    assert "بانتظار تنفيذ المالك بيده" in item.date_basis


def test_0037_q10_records_the_measurement_with_its_limits_and_no_identity():
    _seed37()
    _sync37.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="Q-10").note
    assert "525 دخولاً من 36 مستخدماً متميّزاً" in note
    assert "10.9% من الدخولات (57 من 525)" in note and "50.0% من المستخدمين (18 من 36)" in note
    assert "88.2%" in note and "Edge 87.6%" in note and "لا لوحيَّ مصنَّفاً" in note
    assert "لا سجلَّ لزيارات الصفحات" in note and "لا تمثّل الانتشارَ كلَّه" in note
    assert "لا IP ولا مستخدم" in note and "الخلايا دون 5 مخفيّة" in note
    assert "اقتراحُ صاحب المسار لا حسم" in note


def test_0037_q11_starts_without_any_measurement_and_states_what_is_not_yet_measured():
    _seed37()
    _sync37.sync(RoadmapItem)
    item = RoadmapItem.objects.get(code="Q-11")
    assert "لا مقارِنَ ثانياً" in item.note and "VI-13" in item.note and "لم يُقَس شيءٌ بعدُ" in item.note
    assert "لا طلبَ بعدُ" in item.note and "التزامُ المقعد" in item.date_basis


def test_0037_dbt11_shows_671_open_derived_33_and_never_closes_before_production_is_measured():
    _seed37()
    _sync37.sync(RoadmapItem)
    item = RoadmapItem.objects.get(code="DBT-11")
    note = item.note
    assert "33% = خطوتان من ستّ" in note and "اشتقاقٌ لا قياس" in note
    assert "#671 مفتوحٌ لم يندمج" in note and "#671" not in item.pr
    assert "سقط به عشرةُ اختبارات" in note and "لم يُقَس:" in note and "الإنتاج" in note
    assert "قراءةٌ فقط" in note and "D-28" in note


def test_0037_vi25_closes_with_the_axe_reading_and_the_unverified_ci_part():
    _seed37()
    _sync37.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="VI-25").note
    assert "axe 1 ← 0 على 8 تركيبات" in note and "خطُّ أساس السقّاطة صار {}" in note
    assert "لم يُتحقَّق:" in note and "V-A1 وPK9" in note


def test_0037_records_d27_and_d28_as_decided_by_the_owner_once_and_never_overwrites():
    from datetime import date

    assert _sync37.add_decisions(RoadmapDecision) == ["D-27", "D-28"]
    assert _sync37.add_decisions(RoadmapDecision) == []
    by = {d.code: d for d in RoadmapDecision.objects.all()}
    for code, order in (("D-27", 141), ("D-28", 142)):
        assert (by[code].status, by[code].decider, by[code].decision_date, by[code].sort_order) == (
            "decided",
            "المالك",
            date(2026, 9, 26),
            order,
        )
        assert by[code].recommendation.startswith("[2026-09-26]")
    assert "لا تُعاد" in by["D-27"].title and "90 يوماً" in by["D-28"].title
    RoadmapDecision.objects.filter(code="D-27").update(status="open")
    assert _sync37.add_decisions(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="D-27").status == "open"


def _named37(code, name, current, measured_at, **kw):
    return RoadmapKpi.objects.create(
        code=code, lane="mobile", name=name, current=current, measured_at=measured_at, **kw
    )


def test_0037_records_mk26_va1_and_pk9_and_keeps_the_previous_reading_in_history():
    from datetime import date

    _named37("MK26", "حصّةُ الجوال", None, None, source="خطّة الجوال K26", text_mode=True)
    _named37(
        "V-A1",
        "عقدُ axe",
        1.0,
        date(2026, 9, 25),
        source="لوحة الهويّة A1",
        history=[{"d": "2026-09-21", "v": 2}, {"d": "2026-09-25", "v": 1.0}],
    )
    _named37(
        "PK9",
        "عقدُ axe",
        1.0,
        date(2026, 9, 25),
        source="لوحة الجودة",
        history=[{"d": "2026-09-25", "v": 1.0}],
    )
    assert _sync37.sync_kpis(RoadmapKpi) == ["MK26", "V-A1", "PK9"]
    assert _sync37.sync_kpis(RoadmapKpi) == []
    by = {k.code: k for k in RoadmapKpi.objects.all()}
    assert (by["MK26"].current, by["MK26"].measured_at) == (10.9, date(2026, 9, 26))
    assert "50% من المستخدمين" in by["MK26"].source and "دخولاتٌ لا زيارات" in by["MK26"].source
    assert by["V-A1"].history == [
        {"d": "2026-09-21", "v": 2},
        {"d": "2026-09-25", "v": 1.0},
        {"d": "2026-09-26", "v": 0.0},
    ]
    assert by["PK9"].current == 0.0 and "مرآة V-A1" in by["PK9"].source
    for kpi in by.values():
        assert len(kpi.source) <= 255


def test_0037_leaves_a_remeasured_kpi_and_a_source_that_would_overflow():
    from datetime import date

    _named37("V-A1", "عقدُ axe", 3.0, date(2026, 9, 25), source="س")
    assert _sync37.sync_kpis(RoadmapKpi) == []
    RoadmapKpi.objects.filter(code="V-A1").update(current=1.0, source="س" * 250)
    assert _sync37.sync_kpis(RoadmapKpi) == ["V-A1"]
    assert RoadmapKpi.objects.get(code="V-A1").source == "س" * 250


def test_0037_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    from datetime import date

    _sync37.forwards(_Apps37, None)
    assert RoadmapItem.objects.count() == 0 and RoadmapDecision.objects.count() == 0
    _seed37()
    _named37("V-A1", "عقدُ axe", 1.0, date(2026, 9, 25), source="س", history=[])
    _sync37.forwards(_Apps37, None)

    def snapshot():
        return (
            list(
                RoadmapItem.objects.order_by("code").values_list(
                    "code",
                    "status",
                    "progress",
                    "pr",
                    "title",
                    "criterion",
                    "note",
                    "start_date",
                    "end_date",
                )
            )
            + list(RoadmapKpi.objects.order_by("code").values_list("code", "current", "history"))
            + list(RoadmapDecision.objects.order_by("code").values_list("code", "status"))
        )

    first = snapshot()
    _sync37.forwards(_Apps37, None)
    assert snapshot() == first
    assert RoadmapDecision.objects.filter(code__in=["D-27", "D-28"]).count() == 2
    assert RoadmapItem.objects.get(code="DBT-11").title.startswith("بريدٌ لا يُسلَّم في غياب")


def test_0037_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0037_sync_items_2026_09_26b").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "بالبصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)
    assert not re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", body)


# ── 0038: ساعة المدرسة CLK-01..03 وجدولُ المناوبة DUT-01 (مقترَحةٌ بلا مواعيد بتأكيد المالك) ──

_sync38 = importlib.import_module("roadmap.migrations.0038_school_clock_and_duty_2026_09_26")


class _Apps38:
    @staticmethod
    def get_model(_app, name):
        return RoadmapItem


def test_0038_registers_the_clock_family_and_the_duty_item_once_as_undated_todo():
    assert _sync38.add_new_items(RoadmapItem) == ["CLK-01", "CLK-02", "CLK-03", "DUT-01"]
    assert _sync38.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    for code in ("CLK-01", "CLK-02", "CLK-03", "DUT-01"):
        item = by[code]
        assert (item.lane, item.status, item.progress, item.pr) == ("product", "todo", 0, "")
        assert item.start_date is None and item.end_date is None
        assert item.note.startswith("[2026-09-26]") and len(item.date_basis) <= 120
        assert "الجهدُ غيرُ مقدَّر" in item.note and item.effort == 1.0
    assert [by[c].src for c in ("CLK-01", "CLK-02", "CLK-03", "DUT-01")] == [
        "CLK",
        "CLK",
        "CLK",
        "NEW",
    ]
    assert [by[c].deps for c in ("CLK-01", "CLK-02", "CLK-03", "DUT-01")] == [
        "",
        "CLK-01",
        "CLK-02",
        "CLK-01",
    ]
    assert [by[c].sort_order for c in ("CLK-01", "CLK-02", "CLK-03", "DUT-01")] == [
        755,
        756,
        757,
        758,
    ]


def test_0038_clock_decisions_relayed_from_the_principal_are_notes_not_decisions():
    _sync38.add_new_items(RoadmapItem)
    note = RoadmapItem.objects.get(code="CLK-01").note
    assert "لم تصل جلسةَ الخارطة مباشرةً فتُكتب ملاحظاتٍ لا قراراتٍ محسومة" in note
    assert "المنسّقُ يُسند الإشغالَ والتبديلَ كما هو" in note and "ضرورةٌ تنظيميّةٌ لا تجميليّة" in note
    assert "أين الطالب الآن" in note and "لا سندَ له في الوثائق" in note
    assert "bell_tables" in note and "أكّد المالكُ تسجيلَه مقترَحاً بلا موعد" in note
    assert not RoadmapDecision.objects.exists()


def test_0038_duty_item_waits_for_the_principal_and_has_no_executor_or_date():
    _sync38.add_new_items(RoadmapItem)
    item = RoadmapItem.objects.get(code="DUT-01")
    assert item.gate == "owner" and "ينتظر ردَّ المدير" in item.date_basis
    assert "لا بناءَ قبل جواب المدير" in item.note and "ولا مقعدَ منفِّذاً حتى الجواب" in item.note
    assert "ثمانيةُ أسئلةٍ" in item.criterion and "RLS" in item.criterion
    assert "SOS-20260926-674D" in item.ref


def test_0038_clock_alerts_do_not_rely_on_websocket_and_phase_one_has_no_alert():
    _sync38.add_new_items(RoadmapItem)
    clk2 = RoadmapItem.objects.get(code="CLK-02")
    clk3 = RoadmapItem.objects.get(code="CLK-03")
    assert "بلا تنبيه" in clk2.title and "ولا تنبيهَ في هذه المرحلة" in clk2.criterion
    assert "بلا اعتمادٍ على WebSocket للتوقيت" in clk3.criterion and "Web Push" in clk3.criterion


def test_0038_never_overwrites_an_existing_item():
    _item("DUT-01", "doing", 40, title="أنشأه المطوّر يدوياً")
    assert _sync38.add_new_items(RoadmapItem) == ["CLK-01", "CLK-02", "CLK-03"]
    assert RoadmapItem.objects.get(code="DUT-01").title == "أنشأه المطوّر يدوياً"


def test_0038_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync38.forwards(_Apps38, None)
    assert RoadmapItem.objects.count() == 0
    _item("VI-25", "done", 100)
    _sync38.forwards(_Apps38, None)
    first = list(RoadmapItem.objects.order_by("code").values_list("code", "status", "note"))
    _sync38.forwards(_Apps38, None)
    assert list(RoadmapItem.objects.order_by("code").values_list("code", "status", "note")) == first
    assert (
        RoadmapItem.objects.filter(code__in=["CLK-01", "CLK-02", "CLK-03", "DUT-01"]).count() == 4
    )


def test_0038_orders_follow_0035_and_do_not_collide():
    orders = [row[-1] for row in _sync38.NEW_ITEMS]
    assert orders == [755, 756, 757, 758]
    assert min(orders) > max(
        row[-1]
        for row in importlib.import_module(
            "roadmap.migrations.0035_families_and_published_2026_09_25"
        ).NEW_ITEMS
    )
    assert 754 < min(orders)


def test_0038_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec(
        "roadmap.migrations.0038_school_clock_and_duty_2026_09_26"
    ).origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "بالبصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0039: قراراتُ المالك المؤكَّدة (D-29..D-32) ومركزيّةُ التصدير VI-30a/b وQCC-01b وقراءاتُ المسارات ──

_sync39 = importlib.import_module("roadmap.migrations.0039_sync_items_2026_09_26c")


class _Apps39:
    @staticmethod
    def get_model(_app, name):
        return {
            "RoadmapItem": RoadmapItem,
            "RoadmapKpi": RoadmapKpi,
            "RoadmapDecision": RoadmapDecision,
        }[name]


def _redef39(code):
    return next(row for row in _sync39.REDEFINES if row[0] == code)


def _seed39():
    _item(
        "QCC-01",
        "doing",
        0,
        title=_redef39("QCC-01")[1],
        criterion=_redef39("QCC-01")[3],
    )
    _item("U-02", "doing", 50)
    _item("Q-04", "todo", 0)
    _item("LAY-10", "doing", 50)
    _item("N-047", "doing", 50, pr="#632 #657")
    _item("PUL-01", "todo", 0, gate="owner")
    _item("DBT-11", "doing", 33, criterion=_redef39("DBT-11")[3])
    for code in ("R-1", "LAY-03", "PRP-02a", "OWN-31", "DBT-13", "U-01", "REP-13", "VI-30"):
        _item(code, "todo", 0)


def test_0039_redefines_qcc01_and_dbt11_only_while_title_and_criterion_are_as_last_snapshot():
    _seed39()
    assert _sync39.redefine_items(RoadmapItem) == ["QCC-01", "DBT-11"]
    assert _sync39.redefine_items(RoadmapItem) == []
    qcc = RoadmapItem.objects.get(code="QCC-01")
    assert "/admin/" in qcc.title and "صفحةٌ للمطوّر وحدَه" in qcc.title
    assert "في المنصّة نفسها (لا في /admin/)" in qcc.criterion and "QCC-01b" in qcc.criterion
    assert "القديم:" in qcc.note and "بتأكيد المالك المباشر" in qcc.note
    dbt = RoadmapItem.objects.get(code="DBT-11")
    assert (
        "NotificationLog" in dbt.criterion and "بلا recipient ولا subject ولا body" in dbt.criterion
    )
    assert "وُسِّع المعيارُ بتأكيد المالك المباشر" in dbt.note
    RoadmapItem.objects.filter(code="QCC-01").update(criterion="عدّله المطوّر")
    RoadmapItem.objects.filter(code="DBT-11").update(criterion="عدّله المطوّر")
    assert _sync39.redefine_items(RoadmapItem) == []


def test_0039_moves_each_item_only_from_its_expected_state_and_is_idempotent():
    _seed39()
    expected = ["QCC-01", "U-02", "Q-04", "LAY-10", "N-047", "PUL-01", "DBT-11"]
    assert _sync39.sync(RoadmapItem) == expected
    assert _sync39.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["QCC-01"].status, by["QCC-01"].progress, by["QCC-01"].pr) == ("doing", 50, "#648")
    assert (by["U-02"].status, by["U-02"].progress) == ("done", 100)
    assert (by["Q-04"].status, by["Q-04"].progress, by["Q-04"].pr) == ("doing", 40, "#659")
    assert (by["LAY-10"].status, by["LAY-10"].progress, by["LAY-10"].pr) == ("doing", 67, "#656")
    assert (by["N-047"].progress, by["N-047"].pr) == (50, "#632 #657 #656")
    assert (by["PUL-01"].status, by["PUL-01"].progress, by["PUL-01"].gate) == ("todo", 0, "")
    assert (by["DBT-11"].status, by["DBT-11"].progress) == ("doing", 33)


def test_0039_leaves_items_the_developer_moved():
    _seed39()
    RoadmapItem.objects.filter(code="U-02").update(progress=80)
    RoadmapItem.objects.filter(code="Q-04").update(status="done", progress=100)
    RoadmapItem.objects.filter(code="LAY-10").update(progress=90)
    changed = _sync39.sync(RoadmapItem)
    assert "U-02" not in changed and "Q-04" not in changed and "LAY-10" not in changed
    assert RoadmapItem.objects.get(code="U-02").progress == 80


def test_0039_qcc01_notes_the_wrong_placement_and_never_closes():
    _seed39()
    _sync39.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="QCC-01").note
    assert "في موضعٍ خطأ" in note and "QCC-01b" in note
    assert "لم يصلني إشعارُ جلسة النشر" in note and "اشتقاقٌ لا قياس" in note
    assert "431 اختبارَ حرّاسٍ" in note and RoadmapItem.objects.get(code="QCC-01").status == "doing"


def test_0039_u02_closes_on_the_ls_remote_reading_without_branch_counts_or_paths():
    _seed39()
    _sync39.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="U-02").note
    assert "git ls-remote --heads origin" in note and "لا فرعَ wave3" in note
    assert "لم يُتحقَّق:" in note and "REP-08" in note
    for banned in ("22 فرعاً", "archive/"):
        assert banned not in note


def test_0039_q04_records_the_client_as_done_and_the_backend_and_activation_as_pending():
    _seed39()
    _sync39.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="Q-04").note
    assert "مطفأٌ افتراضاً" in note and "INP بأحداثٍ حقيقيّةٍ لم يُقَس" in note
    assert "D-30" in note and "لا يُحسب قبله MK22" in note and "RUM_ENDPOINT" in note
    assert "40% = خطوتان من خمس" in note and "اشتقاقٌ لا قياس" in note


def test_0039_lay10_and_n047_record_the_merge_and_the_css_numbers_without_closing():
    _seed39()
    _sync39.sync(RoadmapItem)
    lay10 = RoadmapItem.objects.get(code="LAY-10").note
    assert "+10,581 بايتاً" in lay10 and "لا 9.9KB" in lay10 and "463 بايتاً" in lay10
    assert "لم يصلني إشعارُ جلسة النشر" in lay10 and "لم يُتحقَّق:" in lay10
    assert RoadmapItem.objects.get(code="LAY-10").status == "doing"
    assert "لا يُغلق قبل معاينة المالك" in RoadmapItem.objects.get(code="N-047").note


def test_0039_pul01_lifts_the_gate_on_d29_and_keeps_the_technical_exclusion_a_proposal():
    _seed39()
    _sync39.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="PUL-01").note
    assert "D-29" in note and "اقتراحُ مسار المنتج لم يقرّه المالكُ بعد" in note
    assert "لم يُتحقَّق بعدُ" in note


def test_0039_appends_the_notes_once_without_touching_state():
    _seed39()
    codes = ["R-1", "LAY-03", "PRP-02a", "OWN-31", "DBT-13", "U-01", "REP-13", "VI-30"]
    assert _sync39.sync_notes(RoadmapItem) == codes
    assert _sync39.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert all((by[c].status, by[c].progress) == ("todo", 0) for c in codes)
    assert "D-30" in by["R-1"].note and "مالكُ مفتاح الإيقاف" in by["R-1"].note
    assert (
        "**px**" in by["LAY-03"].note
        and "74.5%" in by["LAY-03"].note
        and "1366×625" in by["LAY-03"].note
    )
    assert "1.4%" in by["PRP-02a"].note and "لم يقرّه المالكُ" in by["PRP-02a"].note
    assert "أقصى حدٍّ لا عددُ المجيبين" in by["OWN-31"].note
    assert "2,465 من 5,000 = 49%" in by["DBT-13"].note and "أوامر الاثنين" in by["DBT-13"].note
    assert "07:54 UTC" in by["U-01"].note and "لا توصيةَ" in by["U-01"].note
    assert "لا قرارَ بالانتقال إليه بعدُ" in by["REP-13"].note and "بلا تاريخ" in by["REP-13"].note
    assert "لكلّ التصديرات" in by["VI-30"].note and "VI-30a" in by["VI-30"].note


def test_0039_registers_qcc01b_and_the_export_pair_and_the_warning_item_once():
    from datetime import date

    assert _sync39.add_new_items(RoadmapItem) == ["QCC-01b", "VI-30a", "VI-30b", "VI-55"]
    assert _sync39.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    qcc = by["QCC-01b"]
    assert (qcc.lane, qcc.status, qcc.progress, qcc.deps, qcc.pr) == (
        "ops",
        "doing",
        40,
        "QCC-01",
        "",
    )
    assert qcc.start_date == qcc.end_date == date(2026, 9, 26)
    assert "#674 مفتوحٌ لم يندمج" in qcc.note and "لا يُغلق قبلها" in qcc.note
    assert "11 سطراً" in qcc.note and "خطوتان من خمس" in qcc.note
    a, b = by["VI-30a"], by["VI-30b"]
    assert (a.lane, a.status, a.progress, a.deps) == ("frontend", "todo", 0, "VI-30b")
    assert (b.lane, b.status, b.progress) == ("backend", "doing", 17)
    assert a.start_date is None and b.start_date is None
    assert "لا وعدَ قبل القياس" in a.date_basis and "قياسُ المقعد الأحد 09-27" in a.date_basis
    assert "22 أبطأُ من 300ms" in b.note and "19.9 ثانيةً" in b.note and "متزامنٌ اليوم" in b.note
    assert "قراءةٌ باردةٌ" in b.note and "p95 دافئاً" in b.note and "الافتراضُ الآمن" in b.note
    assert "خطوةٌ من ستّ" in b.note and "لا شيفرةَ بعدُ" in b.note
    w = by["VI-55"]
    assert (w.lane, w.status, w.progress, w.start_date) == ("frontend", "todo", 0, None)
    assert "تعديلُ CLAUDE.md لا تكتبه الخارطةُ" in w.note and "لا قياس" in w.note
    for item in by.values():
        assert item.note.startswith("[2026-09-26]") and len(item.date_basis) <= 120
    assert [by[c].sort_order for c in ("QCC-01b", "VI-30a", "VI-30b", "VI-55")] == [
        759,
        760,
        761,
        762,
    ]


def test_0039_never_overwrites_an_existing_item():
    _item("VI-55", "doing", 10, title="أنشأه المطوّر يدوياً")
    created = _sync39.add_new_items(RoadmapItem)
    assert (
        "VI-55" not in created
        and RoadmapItem.objects.get(code="VI-55").title == "أنشأه المطوّر يدوياً"
    )


def test_0039_records_the_four_confirmed_decisions_once_and_never_overwrites():
    from datetime import date

    assert _sync39.add_decisions(RoadmapDecision) == ["D-29", "D-30", "D-31", "D-32"]
    assert _sync39.add_decisions(RoadmapDecision) == []
    by = {d.code: d for d in RoadmapDecision.objects.all()}
    for code, order in (("D-29", 143), ("D-30", 144), ("D-31", 145), ("D-32", 146)):
        assert (by[code].status, by[code].decider, by[code].decision_date, by[code].sort_order) == (
            "decided",
            "المالك",
            date(2026, 9, 26),
            order,
        )
        assert by[code].recommendation.startswith("[2026-09-26]")
    assert "بصفته مسؤولَ حماية البيانات" in by["D-30"].recommendation
    assert "يخالف حرفَ قاعدة المشروع" in by["D-31"].recommendation
    assert "لا الخارطة" in by["D-32"].recommendation
    RoadmapDecision.objects.filter(code="D-31").update(status="open")
    assert _sync39.add_decisions(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="D-31").status == "open"


def _named39(code, name, current, measured_at, **kw):
    return RoadmapKpi.objects.create(
        code=code, lane="desktop", name=name, current=current, measured_at=measured_at, **kw
    )


def test_0039_creates_ex1_once_with_the_approximate_cold_reading_labelled():
    from datetime import date

    assert _sync39.add_kpis(RoadmapKpi) == ["EX1"]
    assert _sync39.add_kpis(RoadmapKpi) == []
    ex1 = RoadmapKpi.objects.get(code="EX1")
    assert (ex1.baseline, ex1.current, ex1.target, ex1.direction) == (22.0, 22.0, 0.0, "down")
    assert ex1.measured_at == date(2026, 9, 26) and ex1.history == [{"d": "2026-09-26", "v": 22.0}]
    assert "تقريبيّةٌ باردة" in ex1.why and "لا p95" in ex1.why and len(ex1.source) <= 255


def test_0039_records_the_desktop_d1_reading_replacing_the_source_and_keeping_history():
    from datetime import date

    long_source = "س" * 240
    for code, name in (("PK14", "لوحات"), ("V-D1", "لوحات"), ("V-D2", "فيضان")):
        current = 0.0 if code == "V-D2" else 66.0
        _named39(
            code,
            name,
            current,
            date(2026, 9, 25),
            source=long_source,
            history=[{"d": "2026-09-25", "v": current}],
        )
    assert _sync39.sync_kpis(RoadmapKpi) == ["PK14", "V-D1", "V-D2"]
    assert _sync39.sync_kpis(RoadmapKpi) == []
    by = {k.code: k for k in RoadmapKpi.objects.all()}
    assert (by["PK14"].current, by["PK14"].measured_at) == (74.5, date(2026, 9, 26))
    assert by["PK14"].history == [{"d": "2026-09-25", "v": 66.0}, {"d": "2026-09-26", "v": 74.5}]
    assert by["V-D2"].current == 0.0 and by["V-D2"].measured_at == date(2026, 9, 26)
    for kpi in by.values():
        assert len(kpi.source) <= 255 and kpi.source.startswith("D")
        assert "محلّيّ لا إنتاج" in kpi.source


def test_0039_leaves_a_remeasured_kpi():
    from datetime import date

    _named39("PK14", "لوحات", 80.0, date(2026, 9, 26), source="س")
    assert _sync39.sync_kpis(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="PK14").current == 80.0


def test_0039_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    from datetime import date

    _sync39.forwards(_Apps39, None)
    assert RoadmapItem.objects.count() == 0 and RoadmapDecision.objects.count() == 0
    _seed39()
    _named39("PK14", "لوحات", 66.0, date(2026, 9, 25), source="س", history=[])

    _sync39.forwards(_Apps39, None)

    def snapshot():
        return (
            list(
                RoadmapItem.objects.order_by("code").values_list(
                    "code", "status", "progress", "pr", "title", "criterion", "note", "gate"
                )
            )
            + list(RoadmapKpi.objects.order_by("code").values_list("code", "current", "history"))
            + list(RoadmapDecision.objects.order_by("code").values_list("code", "status"))
        )

    first = snapshot()
    _sync39.forwards(_Apps39, None)
    assert snapshot() == first
    assert RoadmapDecision.objects.count() == 4
    assert (
        RoadmapItem.objects.filter(code__in=["QCC-01b", "VI-30a", "VI-30b", "VI-55"]).count() == 4
    )


def test_0039_orders_do_not_collide_with_earlier_blocks():
    orders = [row[-1] for row in _sync39.NEW_ITEMS]
    assert orders == [759, 760, 761, 762] and min(orders) > 758
    assert [row[-1] for row in _sync39.NEW_DECISIONS] == [143, 144, 145, 146]
    assert _sync39.NEW_KPIS[0][-1] == 449


def test_0039_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0039_sync_items_2026_09_26c").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "بالبصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "schoolos-platform",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)
    assert not re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", body)


# ── 0040: مركزيّةُ التصدير VI-30a/b وLAY-11 وD-33 وقراءاتُ المسارات ──

_sync40 = importlib.import_module("roadmap.migrations.0040_sync_items_2026_09_26d")


class _Apps40:
    @staticmethod
    def get_model(_app, name):
        return {
            "RoadmapItem": RoadmapItem,
            "RoadmapKpi": RoadmapKpi,
            "RoadmapDecision": RoadmapDecision,
        }[name]


def _seed40():
    _item("VI-30a", "todo", 0)
    _item("VI-30b", "doing", 17)
    _item("Q-11", "doing", 0)
    _item("H-03", "doing", 70)
    for code, status, progress in (
        ("DBT-01", "todo", 0),
        ("REP-18", "doing", 75),
        ("REP-19", "todo", 0),
        ("DBT-10", "todo", 0),
        ("LAY-10", "doing", 67),
    ):
        _item(code, status, progress)


def test_0040_moves_each_item_only_from_its_expected_state_and_is_idempotent():
    _seed40()
    assert _sync40.sync(RoadmapItem) == ["VI-30a", "VI-30b", "Q-11", "H-03"]
    assert _sync40.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["VI-30a"].status, by["VI-30a"].progress, by["VI-30a"].pr) == ("doing", 50, "")
    assert (by["VI-30b"].status, by["VI-30b"].progress, by["VI-30b"].pr) == ("doing", 50, "#685")
    assert (by["Q-11"].status, by["Q-11"].progress, by["Q-11"].pr) == ("doing", 50, "")
    assert (by["H-03"].status, by["H-03"].progress, by["H-03"].pr) == ("doing", 70, "")


def test_0040_leaves_items_the_developer_moved():
    _seed40()
    RoadmapItem.objects.filter(code="VI-30b").update(progress=60)
    RoadmapItem.objects.filter(code="Q-11").update(status="done", progress=100)
    changed = _sync40.sync(RoadmapItem)
    assert "VI-30b" not in changed and "Q-11" not in changed
    assert RoadmapItem.objects.get(code="VI-30b").progress == 60


def test_0040_export_items_record_open_prs_as_open_and_the_d33_revert():
    _seed40()
    _sync40.sync(RoadmapItem)
    a = RoadmapItem.objects.get(code="VI-30a").note
    assert (
        "#686 مفتوحٌ لم يندمج" in a
        and "D-33" in a
        and "وصل بـ#685" in a
        and "تصير تنزيلاً باسم الملفّ" in a
    )
    assert "صافي CSS 0 بايت" in a and "#685 أوّلاً (اندمج ونُشر) ثمّ #686" in a
    assert "لم يُقَس:" in a and "خطوتان" not in a and "ثلاثٌ من ستّ" in a and "اشتقاقٌ لا قياس" in a
    b = RoadmapItem.objects.get(code="VI-30b").note
    assert "#685 اندمج (main@08e31bd" in b and "ونُشر على الويب والعامل وbeat 16:45" in b
    assert "≈ 19.9ث" in b and "كلَّ ساعة" in b and "لم يُسجَّل نوعٌ direct" in b
    assert "PDF الجدول 156KB/6ث" in b and "لم يُقَس:" in b and "مهمّةُ التنظيف الساعيّة" in b
    assert "EX1" in b and "اشتقاقٌ لا قياس" in b and "ثلاثٌ من ستّ" in b
    assert "ولا يُغلق قبل الأنواع الستّة ومعاينة المالك" in b


def test_0040_q11_and_h03_keep_measurements_and_never_claim_v_k25_or_mk17():
    _seed40()
    _sync40.sync(RoadmapItem)
    q11 = RoadmapItem.objects.get(code="Q-11").note
    assert "63 لقطةً كلُّها حتميّة" in q11 and "0.0006%" in q11 and "V-K25 يبقى 5" in q11
    assert "لا يُحتسب V-K25" in q11 and "ثلاثٌ من ستّ" in q11
    h03 = RoadmapItem.objects.get(code="H-03").note
    assert "#664 مفتوحٌ" in h03 and "MK17 = 0 خارجَ الزخرفيّ" in h03
    assert "لا يُسجَّل MK17 ولا يُغلق البند قبل الدمج" in h03


def test_0040_appends_the_notes_once_without_touching_state():
    _seed40()
    codes = ["REP-18", "REP-19", "DBT-10", "DBT-01", "LAY-10"]
    assert _sync40.sync_notes(RoadmapItem) == codes
    assert _sync40.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert [(by[c].status, by[c].progress) for c in codes] == [
        ("doing", 75),
        ("todo", 0),
        ("todo", 0),
        ("todo", 0),
        ("doing", 67),
    ]
    assert "75% باقية حتى ذلك" in by["REP-18"].note
    assert "معيارُ REP-19 مستوفى" in by["REP-19"].note and "#649 مفتوحٌ لم يندمج" in by["REP-19"].note
    assert "RTO: لا قياسَ أبداً" in by["DBT-10"].note and "بلا نسبةٍ مقترحة" in by["DBT-10"].note
    assert "بندٌ منفصل" in by["LAY-10"].note


def test_0040_registers_lay11_and_n050_once_with_the_measurements_and_the_css_exception():
    from datetime import date

    _item("PRP-04a", "todo", 0)
    assert _sync40.add_new_items(RoadmapItem) == ["LAY-11", "N-050", "VI-56", "N-051"]
    assert _sync40.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    lay = by["LAY-11"]
    assert (lay.lane, lay.status, lay.progress, lay.deps, lay.pr) == (
        "frontend",
        "doing",
        70,
        "LAY-10",
        "",
    )
    assert lay.start_date == date(2026, 9, 26) and lay.end_date is None
    assert "20,801" in lay.note and "52,835px" in lay.note
    assert (
        "26,956 ← 4,419px" in lay.note
        and "37,367 ← 5,424px" in lay.note
        and "≈ 0.9–1.0ث ← 126ms" in lay.note
    )
    assert "+135B" in lay.note and "استثناءُ CSS مسجَّلٌ مرّةً واحدة" in lay.note
    assert "التحميلُ الكسول لم يُبنَ" in lay.note and "لم يُقَس/يُنجَز:" in lay.note
    assert "اقتراحُ الجلسة المنفِّذة" in lay.note and "ولا يُغلق قبلها" in lay.note
    n50 = by["N-050"]
    assert (n50.lane, n50.status, n50.progress, n50.pr, n50.deps) == (
        "quality",
        "doing",
        25,
        "#653",
        "PRP-04a",
    )
    assert "قياسُ المقعد لم يصلني بعدُ" in n50.note and "لا يُغلق قبل الدمج" in n50.note
    assert "اعتمده عند أمين البلاغات، لا لي مباشرةً" in n50.note
    for item in (lay, n50):
        assert item.note.startswith("[2026-09-26]") and len(item.date_basis) <= 120
    assert [by[c].sort_order for c in ("LAY-11", "N-050")] == [763, 764]


def test_0040_never_overwrites_an_existing_item():
    _item("N-050", "done", 100, title="أنشأه المطوّر يدوياً")
    assert _sync40.add_new_items(RoadmapItem) == ["LAY-11", "VI-56", "N-051"]
    assert RoadmapItem.objects.get(code="N-050").title == "أنشأه المطوّر يدوياً"


def test_0040_records_d33_as_the_owners_reversal_once_and_never_overwrites():
    from datetime import date

    assert _sync40.add_decisions(RoadmapDecision) == ["D-33", "D-34"]
    assert _sync40.add_decisions(RoadmapDecision) == []
    d33 = RoadmapDecision.objects.get(code="D-33")
    assert (d33.status, d33.decider, d33.decision_date, d33.sort_order) == (
        "decided",
        "المالك",
        date(2026, 9, 26),
        147,
    )
    assert "تنزيلٌ لا عرض" in d33.options and "أتراجع؛ تحويلٌ إلى تنزيل" in d33.recommendation
    assert d33.blocks == "VI-30a"
    RoadmapDecision.objects.filter(code="D-33").update(status="open")
    assert _sync40.add_decisions(RoadmapDecision) == []
    assert RoadmapDecision.objects.get(code="D-33").status == "open"


def test_0040_adds_the_css_exceptions_log_to_vk01_without_touching_its_value():
    from datetime import date

    RoadmapKpi.objects.create(
        code="V-K01",
        lane="frontend",
        name="حجم CSS المُشحَن",
        current=259134.0,
        measured_at=date(2026, 9, 25),
        why="سبب قديم",
    )
    assert _sync40.sync_kpi_notes(RoadmapKpi) == ["V-K01"]
    assert _sync40.sync_kpi_notes(RoadmapKpi) == []
    kpi = RoadmapKpi.objects.get(code="V-K01")
    assert kpi.current == 259134.0 and kpi.measured_at == date(2026, 9, 25)
    assert kpi.why.startswith("سبب قديم\n[2026-09-26]") and "#688" in kpi.why and "+135B" in kpi.why
    assert "رُفع 260 ← 267KB بقرار المالك المباشر (D-34)" in kpi.why


def test_0040_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync40.forwards(_Apps40, None)
    assert RoadmapItem.objects.count() == 0 and RoadmapDecision.objects.count() == 0
    _seed40()
    _item("PRP-04a", "todo", 0)
    RoadmapKpi.objects.create(code="V-K01", lane="frontend", name="حجم CSS", why="")
    _sync40.forwards(_Apps40, None)

    def snapshot():
        return (
            list(
                RoadmapItem.objects.order_by("code").values_list(
                    "code", "status", "progress", "pr", "note", "sort_order"
                )
            )
            + list(RoadmapKpi.objects.order_by("code").values_list("code", "why"))
            + list(RoadmapDecision.objects.order_by("code").values_list("code", "status"))
        )

    first = snapshot()
    _sync40.forwards(_Apps40, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["LAY-11", "N-050", "VI-56", "N-051"]).count() == 4
    assert RoadmapDecision.objects.filter(code="D-33").count() == 1


def test_0040_orders_follow_0039_and_do_not_collide():
    assert [row[-1] for row in _sync40.NEW_ITEMS] == [763, 764, 765, 766]
    assert [row[-1] for row in _sync40.NEW_DECISIONS] == [147, 148]


def test_0040_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0040_sync_items_2026_09_26d").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "بالبصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "رقمٌ حقيقيّ",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "schoolos-platform",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)
    assert not re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", body)


def test_0040_records_d34_the_267kb_ceiling_as_an_accounting_change_with_the_verified_numbers():
    from datetime import date

    _sync40.add_decisions(RoadmapDecision)
    d34 = RoadmapDecision.objects.get(code="D-34")
    assert (d34.status, d34.decider, d34.decision_date, d34.sort_order) == (
        "decided",
        "المالك",
        date(2026, 9, 26),
        148,
    )
    assert "260KB إلى 267KB" in d34.title and "تغييرٌ محاسبيٌّ" in d34.title
    rec = d34.recommendation
    assert "271,843 ← 265,922" in rec and "−5,921" in rec and "9 ← 8" in rec
    assert "272,972" in rec and "273,408" in rec and "436 بايتاً" in rec
    assert "صافي ≤ 0 مصغَّراً لكلّ طلب" in rec and "أكّد المالكُ بندَ التقليص VI-56" in rec
    assert d34.blocks.startswith("VI-12")


def test_0040_registers_the_css_trimming_item_as_a_todo_with_no_date_and_no_code_yet():
    _sync40.add_new_items(RoadmapItem)
    item = RoadmapItem.objects.get(code="VI-56")
    assert (item.lane, item.status, item.progress, item.deps, item.pr) == (
        "frontend",
        "todo",
        0,
        "VI-12",
        "",
    )
    assert item.start_date is None and item.end_date is None and item.sort_order == 765
    assert "أكّد المالكُ مباشرةً (2026-09-26) بندَ التقليص" in item.note and "غيرُ مقيسة" in item.note
    assert "≈ 470B" in item.note and "لا شيفرةَ بعدُ" in item.note and "لا موعدَ" in item.note
    assert "صفرُ فرقٍ في الأنماط المحسوبة" in item.criterion and len(item.date_basis) <= 120


def test_0040_registers_n051_the_tracked_gitignored_file_guard_as_doing_until_sunday_login_monitoring():
    _sync40.add_new_items(RoadmapItem)
    item = RoadmapItem.objects.get(code="N-051")
    assert (item.lane, item.status, item.progress, item.pr, item.deps) == (
        "ops",
        "doing",
        83,
        "#684",
        "",
    )
    assert item.sort_order == 766 and len(item.date_basis) <= 120
    note = item.note
    assert "#684 اندمج (main@b5b485d" in note and "17:13" in note and "1414 ملفّاً" in note
    assert "لم يُقَس:" in note and "صباحَ الأحد 09-27" in note and "#687" in note
    assert "لم يقرّر بعدُ" in note and "لا يُغلق قبلها" in note and "اشتقاقٌ لا قياس" in note


def test_0040_dbt01_gets_the_mypy_ratchet_note_without_a_pk6_reading():
    _item("DBT-01", "todo", 0)
    _sync40.sync_notes(RoadmapItem)
    note = RoadmapItem.objects.get(code="DBT-01").note
    assert "1735 ← 1730" in note and "لا يُسجَّل في PK6" in note and "#660" in note
    assert not [row for row in _sync40.KPI_WHY_NOTES if row[0] == "PK6"]


# ── 0041: SCH-08 يُغلق بقياسٍ قرائيٍّ شغّله المالكُ على الإنتاج ──

_sync41 = importlib.import_module("roadmap.migrations.0041_sync_items_2026_09_26e")


class _Apps41:
    @staticmethod
    def get_model(_app, name):
        return RoadmapItem


def test_0041_closes_sch08_only_from_its_expected_state_and_is_idempotent():
    _item("SCH-08", "doing", 95)
    assert _sync41.sync(RoadmapItem) == ["SCH-08"]
    assert _sync41.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="SCH-08")
    assert (item.status, item.progress) == ("done", 100)


def test_0041_records_the_measurement_its_source_and_the_reason_the_scheduled_run_will_not_happen():
    _item("SCH-08", "doing", 95)
    _sync41.sync(RoadmapItem)
    note = RoadmapItem.objects.get(code="SCH-08").note
    assert note.startswith("\n[2026-09-26]") or "[2026-09-26]" in note
    assert "شغّله المالكُ بيده على الإنتاج" in note and "قراءةٌ فقط" in note
    assert "15007906" in note and "869" in note and "لا ناقصَ ولا زائدَ" in note
    assert "swapped=1" in note and "متوقَّعٌ لا خلل" in note
    assert "قرارُ الإغلاق لأمين الخارطة" in note and "لن يعمل" in note
    assert "تحفّظ:" in note and "SCH-11" in note and "D-25" in note


def test_0041_leaves_a_sch08_the_developer_moved():
    _item("SCH-08", "doing", 80)
    assert _sync41.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="SCH-08").progress == 80


def test_0041_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync41.forwards(_Apps41, None)
    assert RoadmapItem.objects.count() == 0
    _item("SCH-08", "doing", 95)
    _sync41.forwards(_Apps41, None)
    first = list(RoadmapItem.objects.values_list("code", "status", "progress", "note"))
    _sync41.forwards(_Apps41, None)
    assert list(RoadmapItem.objects.values_list("code", "status", "progress", "note")) == first


def test_0041_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0041_sync_items_2026_09_26e").origin
    body = open(origin, encoding="utf-8").read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0042: أربعُ نشراتٍ بعد 0041 (31 طلباً) وVI-57 (خطوط ملفّات التصدير، اعتمده المالكُ مباشرةً) ──

_sync42 = importlib.import_module("roadmap.migrations.0042_sync_items_2026_09_27")


class _Apps42:
    @staticmethod
    def get_model(_app, name):
        return {
            "RoadmapItem": RoadmapItem,
            "RoadmapKpi": RoadmapKpi,
        }[name]


def _seed42_items():
    for code, status, progress in (
        ("VI-30a", "doing", 50),
        ("VI-30b", "doing", 50),
        ("VI-12", "todo", 0),
        ("LAY-08", "todo", 0),
        ("LAY-03", "doing", 50),
        ("LAY-11", "doing", 70),
        ("H-03", "doing", 70),
        ("QCC-01", "doing", 50),
        ("QCC-01b", "doing", 40),
        ("QCC-02", "todo", 0),
        ("QCC-03", "todo", 0),
        ("DBT-11", "doing", 33),
        ("DBT-01", "todo", 0),
        ("N-047", "doing", 50),
    ):
        _item(code, status, progress)


def test_0042_updates_each_item_only_from_its_expected_state_and_is_idempotent():
    _seed42_items()
    changed = _sync42.sync(RoadmapItem)
    assert set(changed) == {
        "VI-30a",
        "VI-30b",
        "VI-12",
        "LAY-08",
        "LAY-03",
        "LAY-11",
        "H-03",
        "QCC-01",
        "QCC-01b",
        "QCC-02",
        "QCC-03",
        "DBT-11",
        "DBT-01",
        "N-047",
    }
    assert _sync42.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["VI-30a"].status, by["VI-30a"].progress) == ("doing", 83)
    assert (by["VI-30b"].status, by["VI-30b"].progress) == ("doing", 50)
    assert (by["VI-12"].status, by["VI-12"].progress) == ("doing", 85)
    assert (by["LAY-08"].status, by["LAY-08"].progress) == ("doing", 10)
    assert (by["LAY-03"].status, by["LAY-03"].progress) == ("doing", 75)
    assert (by["LAY-11"].status, by["LAY-11"].progress) == ("doing", 88)
    assert (by["H-03"].status, by["H-03"].progress) == ("done", 100)
    assert (by["QCC-01"].status, by["QCC-01"].progress) == ("doing", 83)
    assert (by["QCC-01b"].status, by["QCC-01b"].progress) == ("doing", 80)
    assert (by["QCC-02"].status, by["QCC-02"].progress) == ("doing", 50)
    assert (by["QCC-03"].status, by["QCC-03"].progress) == ("doing", 45)
    assert (by["DBT-11"].status, by["DBT-11"].progress) == ("doing", 70)
    assert (by["DBT-01"].status, by["DBT-01"].progress) == ("doing", 5)
    assert (by["N-047"].status, by["N-047"].progress) == ("doing", 80)


def test_0042_appends_pr_tokens_without_duplicating_existing_ones():
    _item("VI-30b", "doing", 50, pr="#685")
    _item("LAY-03", "doing", 50, pr="#532 #670")
    _sync42.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="VI-30b").pr == "#685 #697 #698"
    assert RoadmapItem.objects.get(code="LAY-03").pr == "#532 #670"


def test_0042_leaves_items_the_developer_moved():
    _seed42_items()
    RoadmapItem.objects.filter(code="VI-12").update(status="doing", progress=40)
    RoadmapItem.objects.filter(code="H-03").update(status="done", progress=100)
    changed = _sync42.sync(RoadmapItem)
    assert "VI-12" not in changed and "H-03" not in changed
    assert RoadmapItem.objects.get(code="VI-12").progress == 40


def test_0042_never_overclaims_closure_where_the_criterion_still_needs_measurement_or_owner_preview():
    _seed42_items()
    _sync42.sync(RoadmapItem)
    by = {i.code: i for i in RoadmapItem.objects.all()}
    vi12 = by["VI-12"].note
    assert "V-K16 يُحدَّث هنا إلى 130" in vi12
    assert "لم يتحقّق بعد" in vi12 and "130 > 100" in vi12 and "doing لا done" in vi12
    dbt11 = by["DBT-11"].note
    assert "المتبقّي من المعيار" in dbt11 and "لا إغلاقَ قبل قياس الإنتاج" in dbt11
    n047 = by["N-047"].note
    assert "رؤيةُ المالك للأثر المرئيّ بعد النشر" in n047 and "لا يُغلق البندُ قبلها" in n047
    qcc02 = by["QCC-02"].note
    assert "لا إغلاقَ بلا قياسٍ مستقلّ" in qcc02
    assert by["QCC-01"].status == "doing" and by["QCC-01b"].status == "doing"


def test_0042_creates_vi57_once_with_owner_direct_approval_note_and_never_overwrites():
    from datetime import date

    assert _sync42.add_new_items(RoadmapItem) == ["VI-57"]
    assert _sync42.add_new_items(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="VI-57")
    assert (item.lane, item.status, item.progress, item.deps, item.sort_order) == (
        "frontend",
        "todo",
        0,
        "VI-30b",
        767,
    )
    assert item.start_date == date(2026, 9, 27) and item.end_date is None
    assert "اعتمده المالكُ مباشرةً" in item.note and "2026-09-27" in item.note
    assert len(item.date_basis) <= 120
    RoadmapItem.objects.filter(code="VI-57").update(title="أعاد المطوّرُ تسميته")
    assert _sync42.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="VI-57").title == "أعاد المطوّرُ تسميته"


def test_0042_updates_kpis_only_from_expected_snapshot_and_is_idempotent():
    from datetime import date

    _kpi("V-K16", 261.0, date(2026, 9, 25))
    _kpi("MK17", 23.0, date(2026, 9, 25))
    _kpi("PK6", 1735.0, date(2026, 9, 25))
    changed = _sync42.sync_kpi_values(RoadmapKpi)
    assert set(changed) == {"V-K16", "MK17", "PK6"}
    assert _sync42.sync_kpi_values(RoadmapKpi) == []
    by = {k.code: k for k in RoadmapKpi.objects.all()}
    assert (by["V-K16"].current, by["V-K16"].measured_at) == (130.0, date(2026, 9, 27))
    assert (by["MK17"].current, by["MK17"].measured_at) == (0.0, date(2026, 9, 27))
    assert (by["PK6"].current, by["PK6"].measured_at) == (1329.0, date(2026, 9, 27))
    assert "test_tailwind_freeze" in by["V-K16"].source
    assert "font_scale.py" in by["MK17"].source
    assert "#660" in by["PK6"].source


def test_0042_leaves_a_kpi_the_developer_remeasured():
    from datetime import date

    _kpi("MK17", 5.0, date(2026, 9, 26))
    assert _sync42.sync_kpi_values(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="MK17").current == 5.0


def test_0042_appends_v_k01_why_note_once_without_touching_its_value():
    from datetime import date

    RoadmapKpi.objects.create(
        code="V-K01",
        lane="frontend",
        name="حجم CSS المُشحَن",
        current=259134.0,
        measured_at=date(2026, 9, 25),
        why="سببٌ قديم",
    )
    assert _sync42.sync_kpi_notes(RoadmapKpi) == ["V-K01"]
    assert _sync42.sync_kpi_notes(RoadmapKpi) == []
    kpi = RoadmapKpi.objects.get(code="V-K01")
    assert kpi.current == 259134.0 and kpi.measured_at == date(2026, 9, 25)
    assert kpi.why.startswith("سببٌ قديم\n[2026-09-27]")
    assert "268KB" in kpi.why and "269KB" in kpi.why and "لم يندمج بعدُ فلا يُسجَّل رقمُه هنا" in kpi.why


def test_0042_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync42.forwards(_Apps42, None)
    assert RoadmapItem.objects.count() == 0

    from datetime import date

    _seed42_items()
    _kpi("V-K16", 261.0, date(2026, 9, 25))
    _kpi("MK17", 23.0, date(2026, 9, 25))
    _kpi("PK6", 1735.0, date(2026, 9, 25))
    _sync42.forwards(_Apps42, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        ) + list(
            RoadmapKpi.objects.order_by("code").values_list(
                "code", "current", "measured_at", "source"
            )
        )

    first = snapshot()
    _sync42.forwards(_Apps42, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code="VI-57").count() == 1


def test_0042_orders_the_new_item_after_0040s_last_slot():
    assert _sync42.NEW_ITEMS[0][-1] == 767


def test_0042_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0042_sync_items_2026_09_27").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0043: ثلاثُ نشراتٍ بعد 0042 (main=7c7b22c) — القرصُ/QCC-02/03 وN-050 وVI-57 وU-33 وREP-24 ──

_sync43 = importlib.import_module("roadmap.migrations.0043_sync_items_2026_09_28")


class _Apps43:
    @staticmethod
    def get_model(_app, name):
        return {
            "RoadmapItem": RoadmapItem,
            "RoadmapKpi": RoadmapKpi,
        }[name]


def _seed43_items():
    for code, status, progress in (
        ("QCC-02", "doing", 50),
        ("QCC-03", "doing", 45),
        ("QCC-01b", "doing", 80),
        ("N-050", "doing", 25),
        ("VI-57", "todo", 0),
        ("LAY-03", "doing", 75),
        ("U-33", "todo", 0),
    ):
        _item(code, status, progress)


def test_0043_updates_each_item_only_from_its_expected_state_and_is_idempotent():
    _seed43_items()
    changed = _sync43.sync(RoadmapItem)
    assert set(changed) == {"QCC-02", "QCC-03", "QCC-01b", "N-050", "VI-57", "LAY-03", "U-33"}
    assert _sync43.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["QCC-02"].status, by["QCC-02"].progress) == ("done", 100)
    assert (by["QCC-03"].status, by["QCC-03"].progress) == ("done", 100)
    assert (by["QCC-01b"].status, by["QCC-01b"].progress) == ("doing", 80)
    assert (by["N-050"].status, by["N-050"].progress) == ("doing", 75)
    assert (by["VI-57"].status, by["VI-57"].progress) == ("doing", 35)
    assert (by["LAY-03"].status, by["LAY-03"].progress) == ("doing", 75)
    assert (by["U-33"].status, by["U-33"].progress) == ("doing", 25)


def test_0043_appends_pr_tokens_without_duplicating_existing_ones():
    _item("QCC-02", "doing", 50, pr="#702")
    _item("U-33", "todo", 0, pr="")
    _sync43.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="QCC-02").pr == "#702 #707"
    assert RoadmapItem.objects.get(code="U-33").pr == "#705 #708 #709 #710 #713"


def test_0043_leaves_items_the_developer_moved():
    _seed43_items()
    RoadmapItem.objects.filter(code="QCC-02").update(status="done", progress=100)
    RoadmapItem.objects.filter(code="LAY-03").update(status="doing", progress=60)
    changed = _sync43.sync(RoadmapItem)
    assert "QCC-02" not in changed and "LAY-03" not in changed
    assert RoadmapItem.objects.get(code="LAY-03").progress == 60


def test_0043_never_touches_qcc04_qcc05_qcc06_and_flags_the_mismatch():
    _item("QCC-04", "todo", 0)
    _item("QCC-05", "todo", 0)
    _item("QCC-06", "todo", 0)
    _seed43_items()
    _sync43.sync(RoadmapItem)
    for code in ("QCC-04", "QCC-05", "QCC-06"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress) == ("todo", 0)
    qcc01b = RoadmapItem.objects.get(code="QCC-01b").note
    assert "لا يطابق تعريفَ هذه الرموز" in qcc01b


def test_0043_flags_n050_page_count_note_as_pending_not_decided():
    _seed43_items()
    _sync43.sync(RoadmapItem)
    n050 = RoadmapItem.objects.get(code="N-050").note
    assert "لا تأكيدٌ مباشرٌ لي" in n050 and "يُترك معلَّقاً" in n050
    assert "صفحةٌ واحدةٌ في كلّ حال" in n050 and "صفحةٍ ثانيةٍ" in n050


def test_0043_creates_rep24_once_and_never_overwrites():
    assert _sync43.add_new_items(RoadmapItem) == ["REP-24"]
    assert _sync43.add_new_items(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-24")
    assert (item.lane, item.status, item.progress, item.sort_order) == ("ops", "todo", 0, 724)
    assert "apply_preview_workload_changes" in item.title
    assert len(item.date_basis) <= 120
    RoadmapItem.objects.filter(code="REP-24").update(status="doing")
    assert _sync43.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-24").status == "doing"


def test_0043_appends_v_k01_why_note_once_correcting_the_0042_claim():
    from datetime import date

    RoadmapKpi.objects.create(
        code="V-K01",
        lane="frontend",
        name="حجم CSS المُشحَن",
        current=259134.0,
        measured_at=date(2026, 9, 25),
        why="[2026-09-27] لم يندمج بعدُ فلا يُسجَّل رقمُه هنا.",
    )
    assert _sync43.sync_kpi_notes(RoadmapKpi) == ["V-K01"]
    assert _sync43.sync_kpi_notes(RoadmapKpi) == []
    kpi = RoadmapKpi.objects.get(code="V-K01")
    assert kpi.current == 259134.0 and kpi.measured_at == date(2026, 9, 25)
    assert "اندمج ونُشر على الإنتاج" in kpi.why and "7c7b22c" in kpi.why


def test_0043_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync43.forwards(_Apps43, None)
    assert RoadmapItem.objects.count() == 0

    from datetime import date

    _seed43_items()
    RoadmapKpi.objects.create(
        code="V-K01",
        lane="frontend",
        name="حجم CSS",
        current=259134.0,
        measured_at=date(2026, 9, 25),
        why="",
    )
    _sync43.forwards(_Apps43, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        ) + list(RoadmapKpi.objects.order_by("code").values_list("code", "current", "why"))

    first = snapshot()
    _sync43.forwards(_Apps43, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code="REP-24").count() == 1


def test_0043_orders_the_new_item_after_0042s_last_slot():
    assert _sync43.NEW_ITEMS[0][-1] == 724


def test_0043_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0043_sync_items_2026_09_28").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0044: إلغاءُ الطباعة، تسميةُ «تصدير»، موجةُ تجويد التوليد، U-01، وMAE ──

_sync44 = importlib.import_module("roadmap.migrations.0044_sync_items_2026_09_29")


class _Apps44:
    @staticmethod
    def get_model(_app, name):
        return {
            "RoadmapItem": RoadmapItem,
            "RoadmapKpi": RoadmapKpi,
        }[name]


def _seed44_items():
    for code, status, progress in (
        ("REP-24", "todo", 0),
        ("REP-10", "doing", 75),
        ("N-050", "doing", 75),
        ("U-33", "doing", 25),
    ):
        _item(code, status, progress)


def test_0044_updates_each_item_only_from_its_expected_state_and_is_idempotent():
    _seed44_items()
    changed = _sync44.sync(RoadmapItem)
    assert set(changed) == {"REP-24", "REP-10", "N-050", "U-33"}
    assert _sync44.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["REP-24"].status, by["REP-24"].progress) == ("done", 100)
    assert (by["REP-10"].status, by["REP-10"].progress) == ("done", 100)
    assert (by["N-050"].status, by["N-050"].progress) == ("doing", 90)
    assert (by["U-33"].status, by["U-33"].progress) == ("doing", 25)


def test_0044_leaves_items_the_developer_moved():
    _seed44_items()
    RoadmapItem.objects.filter(code="REP-24").update(status="doing", progress=50)
    changed = _sync44.sync(RoadmapItem)
    assert "REP-24" not in changed
    assert RoadmapItem.objects.get(code="REP-24").progress == 50


def test_0044_creates_new_items_once_with_correct_status_and_never_overwrites():
    created = _sync44.add_new_items(RoadmapItem)
    assert set(created) == {
        "VI-58",
        "VI-59",
        "SCH-20",
        "SCH-21",
        "MAE-01",
        "MAE-02",
        "MAE-04",
        "MAE-06",
        "MAE-12",
        "MAE-13",
    }
    assert _sync44.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["VI-58"].status, by["VI-58"].progress, by["VI-58"].deps) == ("done", 100, "VI-30")
    assert (by["VI-59"].status, by["VI-59"].progress) == ("todo", 0)
    assert (by["SCH-20"].status, by["SCH-20"].progress) == ("done", 100)
    assert (by["SCH-21"].status, by["SCH-21"].progress, by["SCH-21"].gate) == ("doing", 30, "owner")
    assert (by["MAE-04"].status, by["MAE-04"].progress, by["MAE-04"].gate) == (
        "blocked",
        0,
        "owner",
    )
    assert "لا يُغلق قبل تأكيد المالك المباشر لي" in by["MAE-04"].note
    assert (by["MAE-06"].status, by["MAE-06"].progress, by["MAE-06"].gate) == (
        "blocked",
        60,
        "owner",
    )
    assert "فعلُ مالكٍ مطلوب" in by["MAE-06"].note
    assert (by["MAE-13"].status, by["MAE-13"].progress) == ("blocked", 0)
    RoadmapItem.objects.filter(code="VI-58").update(title="أعاد المطوّرُ تسميته")
    assert _sync44.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="VI-58").title == "أعاد المطوّرُ تسميته"


def test_0044_never_fabricates_undocumented_mae_items():
    _sync44.add_new_items(RoadmapItem)
    for code in (
        "MAE-03",
        "MAE-05",
        "MAE-07",
        "MAE-08",
        "MAE-09",
        "MAE-10",
        "MAE-11",
        "MAE-14",
        "MAE-15",
    ):
        assert not RoadmapItem.objects.filter(code=code).exists()


def test_0044_corrects_n050_criterion_once_and_never_overwrites_a_developer_edit():
    _item(
        "N-050",
        "doing",
        75,
        criterion="ختمٌ...؛ PDF حقيقيٌّ A4 عددُ صفحاته 1 بأسوأ محتوى؛ وحارسٌ يمنع Letter.",
    )
    assert _sync44.correct_fields(RoadmapItem) == ["N-050"]
    criterion = RoadmapItem.objects.get(code="N-050").criterion
    assert "صفحتان بالمجال" in criterion and "عددُ صفحاته 1 بأسوأ محتوى" not in criterion
    assert _sync44.correct_fields(RoadmapItem) == []
    RoadmapItem.objects.filter(code="N-050").update(criterion="عدّلها المطوّرُ يدويّاً")
    assert _sync44.correct_fields(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-050").criterion == "عدّلها المطوّرُ يدويّاً"


def test_0044_updates_kpis_only_from_expected_snapshot_and_is_idempotent():
    from datetime import date

    _kpi("UK4", None, None)
    _kpi("UK5", None, None)
    _kpi("PK3", 823.0, date(2026, 9, 21))
    _kpi("V-K01", 259134.0, date(2026, 9, 25))
    _kpi("PK6", 1329.0, date(2026, 9, 27))
    changed = _sync44.sync_kpi_values(RoadmapKpi)
    assert set(changed) == {"UK4", "UK5", "PK3", "V-K01", "PK6"}
    assert _sync44.sync_kpi_values(RoadmapKpi) == []
    by = {k.code: k for k in RoadmapKpi.objects.all()}
    assert (by["UK4"].current, by["UK4"].measured_at) == (0.0, date(2026, 9, 28))
    assert (by["UK5"].current, by["UK5"].measured_at) == (0.0, date(2026, 9, 28))
    assert (by["PK3"].current, by["PK3"].measured_at) == (0.0, date(2026, 9, 28))
    assert (by["V-K01"].current, by["V-K01"].measured_at) == (275398.0, date(2026, 9, 28))
    assert (by["PK6"].current, by["PK6"].measured_at) == (1247.0, date(2026, 9, 29))
    assert "repair_pii_columns" in by["UK4"].source
    assert "269KB" in by["V-K01"].source
    assert "mypy_ratchet" in by["PK6"].source


def test_0044_with_source_compacts_oldest_reference_on_overflow_keeping_newest():
    class _Kpi:
        pass

    kpi = _Kpi()
    kpi.source = (
        "أساسٌ (مرجعٌ قديمٌ جدّاً من 0031 بتفصيلٍ طويل) (مرجعٌ آخرُ من 0042 بتفصيلٍ طويلٍ أيضاً)" + "س" * 150
    )
    assert len(kpi.source) > 200
    new_note = "0702، بوّابةُ الجودة main@8648d0f5، 2026-09-29: python -m tests.mypy_ratchet"
    result = _sync44._with_source(kpi, new_note)
    assert len(result) <= 255
    assert new_note in result
    assert "مرجعٌ قديمٌ جدّاً من 0031" not in result


def test_0044_leaves_a_kpi_the_developer_remeasured():
    from datetime import date

    _kpi("PK6", 900.0, date(2026, 9, 28))
    assert _sync44.sync_kpi_values(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="PK6").current == 900.0


def test_0044_appends_rk_manual_classification_notes_once_without_touching_values():
    for code in ("RK1", "RK2", "RK3"):
        RoadmapKpi.objects.create(code=code, lane="ops", name="مؤشّر", current=1.0, why="سببٌ قديم")
    assert set(_sync44.sync_kpi_notes(RoadmapKpi)) == {"RK1", "RK2", "RK3"}
    assert _sync44.sync_kpi_notes(RoadmapKpi) == []
    for code in ("RK1", "RK2", "RK3"):
        kpi = RoadmapKpi.objects.get(code=code)
        assert kpi.current == 1.0
        assert "قياسٌ يدويٌّ عند الطلب" in kpi.why


def test_0044_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync44.forwards(_Apps44, None)
    assert RoadmapItem.objects.count() == 0

    from datetime import date

    _seed44_items()
    _kpi("UK4", None, None)
    _kpi("UK5", None, None)
    _kpi("PK3", 823.0, date(2026, 9, 21))
    _kpi("V-K01", 259134.0, date(2026, 9, 25))
    _kpi("PK6", 1329.0, date(2026, 9, 27))
    for code in ("RK1", "RK2", "RK3"):
        RoadmapKpi.objects.create(code=code, lane="ops", name="مؤشّر", current=1.0, why="")
    _sync44.forwards(_Apps44, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note", "criterion"
            )
        ) + list(
            RoadmapKpi.objects.order_by("code").values_list("code", "current", "measured_at", "why")
        )

    first = snapshot()
    _sync44.forwards(_Apps44, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__startswith="MAE-").count() == 6


def test_0044_orders_new_items_after_0043s_last_slot_and_mae_family_starts_at_900():
    orders = {row[0]: row[-1] for row in _sync44.NEW_ITEMS}
    assert orders["VI-58"] == 768 and orders["VI-59"] == 769
    assert orders["SCH-20"] == 770 and orders["SCH-21"] == 771
    assert min(v for k, v in orders.items() if k.startswith("MAE-")) == 900


def test_0044_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0044_sync_items_2026_09_29").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0045: دفعةُ 29/9–1/10 الكبيرة — G2، CP-SAT V2، docs_viewer، عدّادُ الطلاب، استيرادُ القيد ──

_sync45 = importlib.import_module("roadmap.migrations.0045_sync_items_2026_10_02")


class _Apps45:
    @staticmethod
    def get_model(_app, name):
        return {
            "RoadmapItem": RoadmapItem,
            "RoadmapKpi": RoadmapKpi,
        }[name]


def _seed45_items():
    for code, status, progress in (
        ("SCH-20", "done", 100),
        ("SCH-21", "doing", 30),
        ("N-050", "doing", 90),
    ):
        _item(code, status, progress)


def test_0045_updates_each_item_only_from_its_expected_state_and_is_idempotent():
    _seed45_items()
    changed = _sync45.sync(RoadmapItem)
    assert set(changed) == {"SCH-20", "SCH-21", "N-050"}
    assert _sync45.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["SCH-20"].status, by["SCH-20"].progress) == ("done", 100)
    assert (by["SCH-21"].status, by["SCH-21"].progress) == ("doing", 40)
    assert (by["N-050"].status, by["N-050"].progress) == ("doing", 90)
    assert "G2" in by["SCH-21"].note


def test_0045_leaves_items_the_developer_moved():
    _seed45_items()
    RoadmapItem.objects.filter(code="SCH-21").update(status="doing", progress=70)
    changed = _sync45.sync(RoadmapItem)
    assert "SCH-21" not in changed
    assert RoadmapItem.objects.get(code="SCH-21").progress == 70


def test_0045_creates_new_items_once_with_correct_status_and_never_overwrites():
    created = _sync45.add_new_items(RoadmapItem)
    assert set(created) == {
        "QCC-07",
        "QCC-08",
        "N-052",
        "SCH-22",
        "N-053",
        "N-054",
        "N-055",
        "N-056",
        "N-057",
        "N-058",
        "N-059",
    }
    assert _sync45.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["QCC-07"].status, by["QCC-07"].progress) == ("done", 100)
    assert (by["QCC-08"].status, by["QCC-08"].progress) == ("done", 100)
    assert (by["N-052"].status, by["N-052"].progress) == ("done", 100)
    assert (by["SCH-22"].status, by["SCH-22"].progress) == ("doing", 15)
    assert (by["N-053"].status, by["N-053"].progress) == ("done", 100)
    assert (by["N-054"].status, by["N-054"].progress) == ("done", 100)
    assert (by["N-055"].status, by["N-055"].progress) == ("done", 100)
    assert (by["N-056"].status, by["N-056"].progress) == ("doing", 90)
    assert "لم يُنشر تأكيداً بعد" in by["N-056"].note
    assert (by["N-057"].status, by["N-057"].progress) == ("done", 100)
    assert (by["N-058"].status, by["N-058"].progress) == ("done", 100)
    assert (by["N-059"].status, by["N-059"].progress) == ("done", 100)
    RoadmapItem.objects.filter(code="N-057").update(title="أعاد المطوّرُ تسميته")
    assert _sync45.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-057").title == "أعاد المطوّرُ تسميته"


def test_0045_updates_kpis_only_from_expected_snapshot_and_is_idempotent():
    from datetime import date

    _kpi("V-K01", 275398.0, date(2026, 9, 28))
    _kpi("PK6", 1247.0, date(2026, 9, 29))
    changed = _sync45.sync_kpi_values(RoadmapKpi)
    assert set(changed) == {"V-K01", "PK6"}
    assert _sync45.sync_kpi_values(RoadmapKpi) == []
    by = {k.code: k for k in RoadmapKpi.objects.all()}
    assert (by["V-K01"].current, by["V-K01"].measured_at) == (272763.0, date(2026, 10, 1))
    assert (by["PK6"].current, by["PK6"].measured_at) == (1247.0, date(2026, 10, 1))
    assert "2,693" in by["V-K01"].source
    assert "إعادةُ تأكيدٍ" in by["PK6"].source


def test_0045_leaves_a_kpi_the_developer_remeasured():
    from datetime import date

    _kpi("V-K01", 1.0, date(2026, 9, 1))
    assert _sync45.sync_kpi_values(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="V-K01").current == 1.0


def test_0045_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync45.forwards(_Apps45, None)
    assert RoadmapItem.objects.count() == 0

    from datetime import date

    _seed45_items()
    _kpi("V-K01", 275398.0, date(2026, 9, 28))
    _kpi("PK6", 1247.0, date(2026, 9, 29))
    _sync45.forwards(_Apps45, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        ) + list(RoadmapKpi.objects.order_by("code").values_list("code", "current", "measured_at"))

    first = snapshot()
    _sync45.forwards(_Apps45, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["QCC-07", "QCC-08"]).count() == 2


def test_0045_orders_new_items_after_0044s_last_slot():
    orders = {row[0]: row[-1] for row in _sync45.NEW_ITEMS}
    assert orders["QCC-07"] == 772 and orders["QCC-08"] == 773
    assert orders["SCH-22"] == 775
    assert orders["N-059"] == 782


def test_0045_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0045_sync_items_2026_10_02").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0046: نشرُ 2/10 — ADR-0009، رسائلُ المطوّر، حركةُ بطاقة الدخول، VI-13، ومقاييس mypy وCSS ──

_sync46 = importlib.import_module("roadmap.migrations.0046_sync_items_2026_10_02b")


class _Apps46:
    @staticmethod
    def get_model(_app, name):
        return {
            "RoadmapItem": RoadmapItem,
            "RoadmapKpi": RoadmapKpi,
        }[name]


def _seed46_items():
    for code, status, progress in (
        ("N-056", "doing", 90),
        ("N-059", "done", 100),
        ("SCH-22", "doing", 15),
        ("VI-13", "doing", 25),
    ):
        _item(code, status, progress)


def test_0046_updates_each_item_only_from_its_expected_state_and_is_idempotent():
    _seed46_items()
    changed = _sync46.sync(RoadmapItem)
    assert set(changed) == {"N-056", "N-059", "SCH-22"}
    assert _sync46.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-056"].status, by["N-056"].progress) == ("done", 100)
    assert (by["N-059"].status, by["N-059"].progress) == ("done", 100)
    assert (by["SCH-22"].status, by["SCH-22"].progress) == ("doing", 15)
    assert "#769" in by["N-059"].pr and "#773" in by["SCH-22"].pr


def test_0046_leaves_items_the_developer_moved():
    _seed46_items()
    RoadmapItem.objects.filter(code="N-056").update(status="doing", progress=95)
    assert "N-056" not in _sync46.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="N-056").progress == 95


def test_0046_appends_vi13_note_once_without_touching_status_or_progress():
    _seed46_items()
    assert _sync46.sync_notes(RoadmapItem) == ["VI-13"]
    assert _sync46.sync_notes(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="VI-13")
    assert (item.status, item.progress) == ("doing", 25)
    assert "data-visual-mask" in item.note and "لم تُقَس بعدُ" in item.note


def test_0046_creates_new_items_once_and_never_overwrites():
    created = _sync46.add_new_items(RoadmapItem)
    assert set(created) == {"N-060", "N-061", "N-062"}
    assert _sync46.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    for code in ("N-060", "N-061", "N-062"):
        assert (by[code].status, by[code].progress) == ("done", 100)
    assert "ليس MAE-14" in by["N-062"].note
    RoadmapItem.objects.filter(code="N-060").update(title="أعاد المطوّرُ تسميته")
    assert _sync46.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-060").title == "أعاد المطوّرُ تسميته"


def test_0046_updates_kpis_with_measured_values_only_from_expected_snapshot():
    from datetime import date

    _kpi("V-K01", 272763.0, date(2026, 10, 1))
    _kpi("PK6", 1247.0, date(2026, 10, 1))
    assert set(_sync46.sync_kpi_values(RoadmapKpi)) == {"V-K01", "PK6"}
    assert _sync46.sync_kpi_values(RoadmapKpi) == []
    by = {k.code: k for k in RoadmapKpi.objects.all()}
    assert (by["V-K01"].current, by["V-K01"].measured_at) == (272619.0, date(2026, 10, 2))
    assert (by["PK6"].current, by["PK6"].measured_at) == (1221.0, date(2026, 10, 2))
    assert "122 ملفّاً" in by["PK6"].source


def test_0046_leaves_a_kpi_the_developer_remeasured():
    from datetime import date

    _kpi("PK6", 1200.0, date(2026, 10, 1))
    assert _sync46.sync_kpi_values(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="PK6").current == 1200.0


def test_0046_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync46.forwards(_Apps46, None)
    assert RoadmapItem.objects.count() == 0

    from datetime import date

    _seed46_items()
    _kpi("V-K01", 272763.0, date(2026, 10, 1))
    _kpi("PK6", 1247.0, date(2026, 10, 1))
    _sync46.forwards(_Apps46, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        ) + list(RoadmapKpi.objects.order_by("code").values_list("code", "current", "measured_at"))

    first = snapshot()
    _sync46.forwards(_Apps46, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["N-060", "N-061", "N-062"]).count() == 3


def test_0046_orders_new_items_after_0045s_last_slot():
    orders = {row[0]: row[-1] for row in _sync46.NEW_ITEMS}
    assert orders == {"N-060": 783, "N-061": 784, "N-062": 785}


def test_0046_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0046_sync_items_2026_10_02b").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0047: مختبرُ الجدول، عدّادُ المخالفات الواحد، CodeQL، وMAE-09/MAE-11 ──

_sync47 = importlib.import_module("roadmap.migrations.0047_sync_items_2026_10_02c")


class _Apps47:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed47_items():
    _item("SCH-19", "doing", 60)
    _item("SCH-21", "doing", 40)
    _item("SCH-22", "doing", 15)


def test_0047_appends_notes_once_without_touching_status_or_progress():
    _seed47_items()
    assert set(_sync47.sync_notes(RoadmapItem)) == {"SCH-19", "SCH-21", "SCH-22"}
    assert _sync47.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["SCH-19"].status, by["SCH-19"].progress) == ("doing", 60)
    assert (by["SCH-21"].status, by["SCH-21"].progress) == ("doing", 40)
    assert (by["SCH-22"].status, by["SCH-22"].progress) == ("doing", 15)
    assert "#774" in by["SCH-22"].note and "لم يُنشر بعدُ" in by["SCH-22"].note
    assert "لا قياسٌ" in by["SCH-19"].note and "#779" in by["SCH-19"].note
    assert "#777" in by["SCH-21"].note


def test_0047_creates_new_items_once_with_honest_status_and_never_overwrites():
    created = _sync47.add_new_items(RoadmapItem)
    assert set(created) == {"N-063", "SCH-23", "MAE-09", "MAE-11"}
    assert _sync47.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-063"].status, by["N-063"].progress) == ("done", 100)
    assert (by["SCH-23"].status, by["SCH-23"].progress) == ("doing", 90)
    assert "مدموجٌ ولم يُنشر" in by["SCH-23"].note
    assert (by["MAE-09"].status, by["MAE-09"].progress) == ("doing", 50)
    assert "اشتقاقٌ" in by["MAE-09"].note
    assert (by["MAE-11"].status, by["MAE-11"].progress) == ("done", 100)
    RoadmapItem.objects.filter(code="MAE-11").update(title="أعاد المطوّرُ تسميته")
    assert _sync47.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="MAE-11").title == "أعاد المطوّرُ تسميته"


def test_0047_still_never_fabricates_the_other_mae_items():
    _sync47.add_new_items(RoadmapItem)
    for code in ("MAE-03", "MAE-05", "MAE-07", "MAE-08", "MAE-10", "MAE-14", "MAE-15"):
        assert not RoadmapItem.objects.filter(code=code).exists()


def test_0047_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync47.forwards(_Apps47, None)
    assert RoadmapItem.objects.count() == 0
    _seed47_items()
    _sync47.forwards(_Apps47, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync47.forwards(_Apps47, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["N-063", "SCH-23", "MAE-09", "MAE-11"]).count() == 4


def test_0047_orders_new_items_after_0046s_last_slot_and_mae_continues_at_906():
    orders = {row[0]: row[-1] for row in _sync47.NEW_ITEMS}
    assert orders == {"N-063": 786, "SCH-23": 787, "MAE-09": 906, "MAE-11": 907}


def test_0047_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0047_sync_items_2026_10_02c").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0048: إغلاقُ SCH-23 وزرُّ الرجوع في صفحات الأخطاء ──

_sync48 = importlib.import_module("roadmap.migrations.0048_sync_items_2026_10_02d")


class _Apps48:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def test_0048_closes_sch23_only_from_its_expected_state_and_is_idempotent():
    _item("SCH-23", "doing", 90)
    assert _sync48.sync(RoadmapItem) == ["SCH-23"]
    assert _sync48.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="SCH-23")
    assert (item.status, item.progress) == ("done", 100)
    assert "عدمُ تطابقٍ = 0" in item.note and "لا حكمٌ بالسببيّة" in item.note


def test_0048_leaves_sch23_if_the_developer_moved_it():
    _item("SCH-23", "doing", 95)
    assert _sync48.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="SCH-23").progress == 95


def test_0048_appends_rep10_note_once_without_touching_status():
    _item("REP-10", "done", 100)
    assert _sync48.sync_notes(RoadmapItem) == ["REP-10"]
    assert _sync48.sync_notes(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-10")
    assert (item.status, item.progress) == ("done", 100)
    assert "#737" in item.note


def test_0048_creates_new_items_once_and_never_overwrites():
    created = _sync48.add_new_items(RoadmapItem)
    assert set(created) == {
        "N-064",
        "SCH-24",
        "N-065",
        "N-066",
        "N-067",
        "N-068",
        "N-069",
        "N-070",
    }
    assert _sync48.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    item = by["N-064"]
    assert (item.status, item.progress, item.deps, item.sort_order) == ("done", 100, "N-059", 788)
    assert (by["SCH-24"].status, by["SCH-24"].progress) == ("done", 100)
    assert (by["N-065"].status, by["N-065"].progress) == ("done", 100)
    assert (by["N-066"].status, by["N-066"].progress) == ("doing", 60)
    assert "حذفُ العمود القديم" in by["N-066"].note and "لا إغلاق" in by["N-066"].note
    assert (by["N-067"].status, by["N-067"].progress) == ("done", 100)
    assert "#744" in by["SCH-24"].pr and "#751" in by["N-065"].pr and "#735" in by["N-066"].pr
    assert (by["N-068"].status, by["N-068"].progress) == ("done", 100)
    assert "لا قياسَ إنتاجيَّ" in by["N-068"].note
    assert (by["N-069"].status, by["N-069"].progress) == ("done", 100)
    assert (by["N-070"].status, by["N-070"].progress) == ("done", 100)
    RoadmapItem.objects.filter(code="N-064").update(title="أعاد المطوّرُ تسميته")
    assert _sync48.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-064").title == "أعاد المطوّرُ تسميته"


def test_0048_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync48.forwards(_Apps48, None)
    assert RoadmapItem.objects.count() == 0
    _item("SCH-23", "doing", 90)
    _sync48.forwards(_Apps48, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync48.forwards(_Apps48, None)
    assert snapshot() == first
    assert (
        RoadmapItem.objects.filter(code__in=["N-064", "SCH-24", "N-065", "N-066", "N-067"]).count()
        == 5
    )


def test_0048_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0048_sync_items_2026_10_02d").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0049: تسريعُ CI، إيقاعُ 8500، وسدُّ فجواتٍ قديمةٍ كشفتها مقابلةُ المدموج بالخارطة ──

_sync49 = importlib.import_module("roadmap.migrations.0049_sync_items_2026_10_02e")


class _Apps49:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed49_items():
    _item("SCH-23", "done", 100)
    _item("N-069", "done", 100)
    _item("REP-10", "done", 100)
    _item("MAE-11", "done", 100)


def test_0049_appends_notes_once_without_touching_status_or_progress():
    _seed49_items()
    assert set(_sync49.sync_notes(RoadmapItem)) == {"SCH-23", "N-069", "REP-10", "MAE-11"}
    assert _sync49.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    for code in ("SCH-23", "N-069", "REP-10", "MAE-11"):
        assert (by[code].status, by[code].progress) == ("done", 100)
    assert "#789" in by["SCH-23"].note and "لم يُقَس بعدُ" in by["SCH-23"].note
    assert "#794" in by["N-069"].note and "(ب)" in by["N-069"].note
    for n in ("#690", "#695", "#712", "#721", "#755", "#771", "#778", "#780", "#792"):
        assert n in by["MAE-11"].note


def test_0049_creates_new_items_once_with_honest_status_and_never_overwrites():
    created = _sync49.add_new_items(RoadmapItem)
    assert set(created) == {"N-071", "N-072", "N-073"}
    assert _sync49.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-071"].status, by["N-071"].progress) == ("doing", 90)
    assert "merge_group" in by["N-071"].note and "فلا done" in by["N-071"].note
    assert (by["N-072"].status, by["N-072"].progress) == ("doing", 90)
    assert "لا قياسَ رجعيّاً" in by["N-072"].note
    assert (by["N-073"].status, by["N-073"].progress) == ("done", 100)
    assert "#691" in by["N-073"].pr and "#694" in by["N-073"].pr
    RoadmapItem.objects.filter(code="N-071").update(title="أعاد المطوّرُ تسميته")
    assert _sync49.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-071").title == "أعاد المطوّرُ تسميته"


def test_0049_updates_css_kpi_only_from_expected_snapshot_and_is_idempotent():
    from datetime import date

    _kpi("V-K01", 272619.0, date(2026, 10, 2))
    assert _sync49.sync_kpi_values(RoadmapKpi) == ["V-K01"]
    assert _sync49.sync_kpi_values(RoadmapKpi) == []
    kpi = RoadmapKpi.objects.get(code="V-K01")
    assert (kpi.current, kpi.measured_at) == (273053.0, date(2026, 10, 2))
    assert "2,403" in kpi.source


def test_0049_leaves_a_kpi_the_developer_remeasured():
    from datetime import date

    _kpi("V-K01", 270000.0, date(2026, 10, 2))
    assert _sync49.sync_kpi_values(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="V-K01").current == 270000.0


def test_0049_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync49.forwards(_Apps49, None)
    assert RoadmapItem.objects.count() == 0

    from datetime import date

    _seed49_items()
    _kpi("V-K01", 272619.0, date(2026, 10, 2))
    _sync49.forwards(_Apps49, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        ) + list(RoadmapKpi.objects.order_by("code").values_list("code", "current", "measured_at"))

    first = snapshot()
    _sync49.forwards(_Apps49, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["N-071", "N-072", "N-073"]).count() == 3


def test_0049_orders_new_items_after_0048s_last_slot():
    orders = {row[0]: row[-1] for row in _sync49.NEW_ITEMS}
    assert orders == {"N-071": 796, "N-072": 797, "N-073": 798}


def test_0049_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0049_sync_items_2026_10_02e").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0050: رصدُ المعلّم الفعليّ، امتثالُ PDPPL، إعادةُ تخطيط QCC، وقياسُ pytest ──

_sync50 = importlib.import_module("roadmap.migrations.0050_sync_items_2026_10_03")


class _Apps50:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed50_items():
    _item("SCH-23", "done", 100)
    _item("N-069", "done", 100)
    _item("N-072", "doing", 90)
    _item("SCH-19", "doing", 60)


def test_0050_appends_notes_once_without_touching_status_or_progress():
    _seed50_items()
    assert set(_sync50.sync_notes(RoadmapItem)) == {"SCH-23", "N-069", "N-072", "SCH-19"}
    assert _sync50.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["SCH-23"].status, by["SCH-23"].progress) == ("done", 100)
    assert (by["N-072"].status, by["N-072"].progress) == ("doing", 90)
    assert (by["SCH-19"].status, by["SCH-19"].progress) == ("doing", 60)
    assert "33:17" in by["SCH-23"].note and "لم تتحقّق من السبب" in by["SCH-23"].note
    assert "خطُّ أساسٍ مخلوطٌ" in by["N-072"].note
    assert "#795" in by["SCH-19"].note


def test_0050_creates_new_items_once_with_honest_status_and_never_overwrites():
    created = _sync50.add_new_items(RoadmapItem)
    assert set(created) == {"N-074", "N-075", "QCC-09"}
    assert _sync50.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-074"].status, by["N-074"].progress) == ("doing", 30)
    assert "لا تخزين ولا هجرة بعد" in by["N-074"].note
    assert (by["N-075"].status, by["N-075"].progress) == ("done", 100)
    assert "لم يصلني قياسٌ" in by["N-075"].note
    assert (by["QCC-09"].status, by["QCC-09"].progress) == ("doing", 90)
    assert "لم يُنشر بعد" in by["QCC-09"].note
    RoadmapItem.objects.filter(code="N-075").update(title="أعاد المطوّرُ تسميته")
    assert _sync50.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-075").title == "أعاد المطوّرُ تسميته"


def test_0050_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync50.forwards(_Apps50, None)
    assert RoadmapItem.objects.count() == 0
    _seed50_items()
    _sync50.forwards(_Apps50, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync50.forwards(_Apps50, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["N-074", "N-075", "QCC-09"]).count() == 3


def test_0050_orders_new_items_after_0049s_last_slot():
    orders = {row[0]: row[-1] for row in _sync50.NEW_ITEMS}
    assert orders == {"N-074": 799, "N-075": 800, "QCC-09": 801}


def test_0050_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0050_sync_items_2026_10_03").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0051: ADR/صلاحيّات، تشفيرُ الميلاد، ساعةُ المولّد، المغادرون، ومقاييسُ mypy وCSS ──

_sync51 = importlib.import_module("roadmap.migrations.0051_sync_items_2026_10_03b")


class _Apps51:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed51_items():
    _item("N-060", "done", 100)
    _item("N-074", "doing", 30)
    _item("QCC-09", "doing", 90)
    _item("N-068", "done", 100)
    _item("SCH-21", "doing", 40)


def test_0051_appends_notes_once_without_touching_status_or_progress():
    _seed51_items()
    assert set(_sync51.sync_notes(RoadmapItem)) == {"N-060", "N-074", "QCC-09", "N-068", "SCH-21"}
    assert _sync51.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-060"].status, by["N-060"].progress) == ("done", 100)
    assert (by["QCC-09"].status, by["QCC-09"].progress) == ("doing", 90)
    assert (by["SCH-21"].status, by["SCH-21"].progress) == ("doing", 40)
    assert "D-118م" in by["N-060"].note and "be7df53" in by["N-074"].note
    assert "لم تصلني بعدُ" in by["QCC-09"].note
    assert "لا أُغلق G6" in by["SCH-21"].note


def test_0051_creates_new_items_once_with_honest_status_and_never_overwrites():
    created = _sync51.add_new_items(RoadmapItem)
    assert set(created) == {"N-076", "N-077", "SCH-25", "N-078", "N-079"}
    assert _sync51.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-076"].status, by["N-076"].progress, by["N-076"].gate) == ("doing", 50, "owner")
    assert "المتبقّي: الملءُ على الإنتاج" in by["N-076"].note
    assert (by["N-077"].status, by["N-077"].progress) == ("done", 100)
    assert (by["SCH-25"].status, by["SCH-25"].progress) == ("doing", 60)
    assert "لا أسجّله قراراً" in by["SCH-25"].note
    assert (by["N-078"].status, by["N-078"].progress) == ("done", 100)
    assert "bde41f1" in by["N-078"].date_basis
    assert (by["N-079"].status, by["N-079"].progress) == ("doing", 90)
    assert all(len(i.date_basis) <= 120 for i in by.values())
    RoadmapItem.objects.filter(code="N-077").update(title="أعاد المطوّرُ تسميته")
    assert _sync51.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-077").title == "أعاد المطوّرُ تسميته"


def test_0051_updates_kpis_with_measured_values_only_from_expected_snapshot():
    from datetime import date

    _kpi("V-K01", 273053.0, date(2026, 10, 2))
    _kpi("PK6", 1221.0, date(2026, 10, 2))
    assert set(_sync51.sync_kpi_values(RoadmapKpi)) == {"V-K01", "PK6"}
    assert _sync51.sync_kpi_values(RoadmapKpi) == []
    by = {k.code: k for k in RoadmapKpi.objects.all()}
    assert (by["V-K01"].current, by["V-K01"].measured_at) == (273111.0, date(2026, 10, 3))
    assert (by["PK6"].current, by["PK6"].measured_at) == (1219.0, date(2026, 10, 3))
    assert "shipped_size" in by["V-K01"].source and "122 ملفّاً" in by["PK6"].source


def test_0051_leaves_a_kpi_the_developer_remeasured():
    from datetime import date

    _kpi("PK6", 1200.0, date(2026, 10, 2))
    assert _sync51.sync_kpi_values(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="PK6").current == 1200.0


def test_0051_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync51.forwards(_Apps51, None)
    assert RoadmapItem.objects.count() == 0

    from datetime import date

    _seed51_items()
    _kpi("V-K01", 273053.0, date(2026, 10, 2))
    _kpi("PK6", 1221.0, date(2026, 10, 2))
    _sync51.forwards(_Apps51, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        ) + list(RoadmapKpi.objects.order_by("code").values_list("code", "current", "measured_at"))

    first = snapshot()
    _sync51.forwards(_Apps51, None)
    assert snapshot() == first
    assert (
        RoadmapItem.objects.filter(code__in=["N-076", "N-077", "SCH-25", "N-078", "N-079"]).count()
        == 5
    )


def test_0051_orders_new_items_after_0050s_last_slot():
    orders = {row[0]: row[-1] for row in _sync51.NEW_ITEMS}
    assert orders == {"N-076": 802, "N-077": 803, "SCH-25": 804, "N-078": 805, "N-079": 806}


def test_0051_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0051_sync_items_2026_10_03b").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0052: «حالةُ اليوم» QCC-10 وإغلاقُ N-079 ──

_sync52 = importlib.import_module("roadmap.migrations.0052_sync_items_2026_10_03c")


class _Apps52:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def test_0052_closes_n079_only_from_its_expected_state_and_is_idempotent():
    _item("N-079", "doing", 90)
    assert _sync52.sync(RoadmapItem) == ["N-079"]
    assert _sync52.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="N-079")
    assert (item.status, item.progress) == ("done", 100)
    assert "سلفٌ للإيداع 2eb36411" in item.note


def test_0052_leaves_n079_if_the_developer_moved_it():
    _item("N-079", "doing", 95)
    assert _sync52.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-079").progress == 95


def test_0052_creates_qcc10_once_with_owner_gate_and_never_overwrites():
    assert _sync52.add_new_items(RoadmapItem) == ["QCC-10"]
    assert _sync52.add_new_items(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="QCC-10")
    assert (item.status, item.progress, item.gate, item.sort_order) == ("doing", 50, "owner", 807)
    assert "لم يُقَس" in item.note and len(item.date_basis) <= 120
    RoadmapItem.objects.filter(code="QCC-10").update(title="أعاد المطوّرُ تسميته")
    assert _sync52.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="QCC-10").title == "أعاد المطوّرُ تسميته"


def test_0052_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync52.forwards(_Apps52, None)
    assert RoadmapItem.objects.count() == 0
    _item("N-079", "doing", 90)
    _sync52.forwards(_Apps52, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync52.forwards(_Apps52, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code="QCC-10").count() == 1


def test_0052_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0052_sync_items_2026_10_03c").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0053: اتّساعُ حماية المحو، حرّاسُ CI، تخطيطُ سجلّ الكادر، وهامشُ CSS ──

_sync53 = importlib.import_module("roadmap.migrations.0053_sync_items_2026_10_03d")


class _Apps53:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed53_items():
    _item("N-075", "done", 100)
    _item("MAE-11", "done", 100)


def test_0053_appends_notes_once_without_touching_status_or_progress():
    _seed53_items()
    assert set(_sync53.sync_notes(RoadmapItem)) == {"N-075", "MAE-11"}
    assert _sync53.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-075"].status, by["N-075"].progress) == ("done", 100)
    assert "#805" in by["N-075"].note and "#810" in by["N-075"].note
    assert "بلا قياسِ تشغيلِ محوٍ" in by["N-075"].note
    for n in ("#800", "#802", "#808", "#811"):
        assert n in by["MAE-11"].note


def test_0053_creates_new_items_once_with_honest_status_and_never_overwrites():
    created = _sync53.add_new_items(RoadmapItem)
    assert set(created) == {"N-080", "N-081"}
    assert _sync53.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-080"].status, by["N-080"].progress) == ("done", 100)
    assert (by["N-081"].status, by["N-081"].progress) == ("doing", 90)
    assert "لم يُنشر بعدُ" in by["N-081"].note
    assert all(len(i.date_basis) <= 120 for i in by.values())
    RoadmapItem.objects.filter(code="N-080").update(title="أعاد المطوّرُ تسميته")
    assert _sync53.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-080").title == "أعاد المطوّرُ تسميته"


def test_0053_updates_css_kpi_only_from_expected_snapshot_and_is_idempotent():
    from datetime import date

    _kpi("V-K01", 273111.0, date(2026, 10, 3))
    assert _sync53.sync_kpi_values(RoadmapKpi) == ["V-K01"]
    assert _sync53.sync_kpi_values(RoadmapKpi) == []
    kpi = RoadmapKpi.objects.get(code="V-K01")
    assert (kpi.current, kpi.measured_at) == (273230.0, date(2026, 10, 3))
    assert "2,226" in kpi.source


def test_0053_leaves_a_kpi_the_developer_remeasured():
    from datetime import date

    _kpi("V-K01", 270000.0, date(2026, 10, 3))
    assert _sync53.sync_kpi_values(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="V-K01").current == 270000.0


def test_0053_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync53.forwards(_Apps53, None)
    assert RoadmapItem.objects.count() == 0

    from datetime import date

    _seed53_items()
    _kpi("V-K01", 273111.0, date(2026, 10, 3))
    _sync53.forwards(_Apps53, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        ) + list(RoadmapKpi.objects.order_by("code").values_list("code", "current", "measured_at"))

    first = snapshot()
    _sync53.forwards(_Apps53, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["N-080", "N-081"]).count() == 2


def test_0053_orders_new_items_after_0052s_last_slot():
    orders = {row[0]: row[-1] for row in _sync53.NEW_ITEMS}
    assert orders == {"N-080": 808, "N-081": 809}


def test_0053_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0053_sync_items_2026_10_03d").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0054: إغلاقُ N-081، تقدّمُ N-074، ملاحظاتُ المحو وجودة الجدول، وهامشُ CSS ──

_sync54 = importlib.import_module("roadmap.migrations.0054_sync_items_2026_10_03e")


class _Apps54:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed54_items():
    _item("N-081", "doing", 90)
    _item("N-074", "doing", 30)
    _item("N-075", "done", 100)
    _item("N-071", "doing", 90)
    _item("SCH-25", "doing", 60)
    _item("QCC-10", "doing", 50)


def test_0054_updates_each_item_only_from_its_expected_state_and_is_idempotent():
    _seed54_items()
    assert set(_sync54.sync(RoadmapItem)) == {"N-081", "N-074"}
    assert _sync54.sync(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-081"].status, by["N-081"].progress) == ("done", 100)
    assert (by["N-074"].status, by["N-074"].progress) == ("doing", 70)
    assert "عدمُ" not in by["N-081"].note and "0404" in by["N-081"].note
    assert "محجوبٌ بقرار المالك" in by["N-074"].note and "لا قياس" in by["N-074"].note
    assert "#812" in by["N-074"].pr


def test_0054_leaves_items_the_developer_moved():
    _seed54_items()
    RoadmapItem.objects.filter(code="N-074").update(progress=80)
    assert "N-074" not in _sync54.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="N-074").progress == 80


def test_0054_appends_notes_once_without_touching_status_or_progress():
    _seed54_items()
    assert set(_sync54.sync_notes(RoadmapItem)) == {"N-075", "N-071", "SCH-25", "QCC-10"}
    assert _sync54.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-075"].status, by["N-075"].progress) == ("done", 100)
    assert (by["QCC-10"].status, by["QCC-10"].progress) == ("doing", 50)
    assert "get_school" in by["N-075"].note and "#813" in by["N-075"].note
    assert "#815" in by["N-071"].note
    assert "#817" in by["SCH-25"].note and "لا أسجّل حكماً" in by["SCH-25"].note
    assert "#818" in by["QCC-10"].note and "لم يُنشر بعدُ" in by["QCC-10"].note


def test_0054_updates_kpis_with_measured_values_only_from_expected_snapshot():
    from datetime import date

    _kpi("V-K01", 273230.0, date(2026, 10, 3))
    _kpi("PK6", 1219.0, date(2026, 10, 3))
    assert set(_sync54.sync_kpi_values(RoadmapKpi)) == {"V-K01", "PK6"}
    assert _sync54.sync_kpi_values(RoadmapKpi) == []
    by = {k.code: k for k in RoadmapKpi.objects.all()}
    assert (by["V-K01"].current, by["V-K01"].measured_at) == (274921.0, date(2026, 10, 3))
    assert (by["PK6"].current, by["PK6"].measured_at) == (1217.0, date(2026, 10, 3))
    assert "535" in by["V-K01"].source and "121 ملفّاً" in by["PK6"].source


def test_0054_leaves_a_kpi_the_developer_remeasured():
    from datetime import date

    _kpi("V-K01", 270000.0, date(2026, 10, 3))
    assert _sync54.sync_kpi_values(RoadmapKpi) == []
    assert RoadmapKpi.objects.get(code="V-K01").current == 270000.0


def test_0054_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync54.forwards(_Apps54, None)
    assert RoadmapItem.objects.count() == 0

    from datetime import date

    _seed54_items()
    _kpi("V-K01", 273230.0, date(2026, 10, 3))
    _kpi("PK6", 1219.0, date(2026, 10, 3))
    _sync54.forwards(_Apps54, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        ) + list(RoadmapKpi.objects.order_by("code").values_list("code", "current", "measured_at"))

    first = snapshot()
    _sync54.forwards(_Apps54, None)
    assert snapshot() == first


def test_0054_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0054_sync_items_2026_10_03e").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0055: نشرُ #818، وبندا N-082 وN-083، وتسجيلُ #822 في SCH-22 ──

_sync55 = importlib.import_module("roadmap.migrations.0055_sync_items_2026_10_03f")


class _Apps55:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed55_items():
    _item("QCC-10", "doing", 50)
    _item("SCH-22", "doing", 15)


def test_0055_appends_notes_once_without_touching_status_or_progress():
    _seed55_items()
    assert set(_sync55.sync_notes(RoadmapItem)) == {"QCC-10", "SCH-22"}
    assert _sync55.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["QCC-10"].status, by["QCC-10"].progress) == ("doing", 50)
    assert (by["SCH-22"].status, by["SCH-22"].progress) == ("doing", 15)
    assert "#818" in by["QCC-10"].note and "لم يُقَس" in by["QCC-10"].note
    assert "#822" in by["SCH-22"].note and "D-166م" in by["SCH-22"].note


def test_0055_creates_new_items_without_overwriting_existing():
    _seed55_items()
    _item("N-082", "done", 100)
    assert _sync55.add_new_items(RoadmapItem) == ["N-083"]
    assert _sync55.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-082"].status, by["N-082"].progress) == ("done", 100)
    assert (by["N-083"].status, by["N-083"].progress) == ("doing", 25)
    assert by["N-083"].pr == "#819" and "لا انحرافَ في المؤشّرات" in by["N-083"].note
    assert "لم يُنشر" not in by["N-083"].note


def test_0055_new_items_are_doing_not_done_until_their_pr_and_second_commit_land():
    rows = {row[0]: row for row in _sync55.NEW_ITEMS}
    assert rows["N-082"][6] == "doing" and rows["N-082"][13] == "#820"
    assert rows["N-083"][6] == "doing" and rows["N-083"][13] == "#819"
    assert all(len(row[10]) <= 120 for row in rows.values())


def test_0055_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync55.forwards(_Apps55, None)
    assert RoadmapItem.objects.count() == 0
    _seed55_items()
    _sync55.forwards(_Apps55, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync55.forwards(_Apps55, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["N-082", "N-083"]).count() == 2


def test_0055_orders_new_items_after_0053s_last_slot():
    orders = {row[0]: row[-1] for row in _sync55.NEW_ITEMS}
    assert orders == {"N-082": 810, "N-083": 811}


def test_0055_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0055_sync_items_2026_10_03f").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0056: إغلاقُ N-082 بنشر #820 و#823، وملاحظتا N-050 (#824) وN-069 (#797) ──

_sync56 = importlib.import_module("roadmap.migrations.0056_sync_items_2026_10_03g")


class _Apps56:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed56_items():
    _item("N-082", "doing", 50)
    _item("N-050", "doing", 75)
    _item("N-069", "done", 100)


def test_0056_closes_n082_only_from_its_expected_state_and_is_idempotent():
    _seed56_items()
    assert _sync56.sync(RoadmapItem) == ["N-082"]
    assert _sync56.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="N-082")
    assert (item.status, item.progress) == ("done", 100)
    assert "#823" in item.pr
    assert "لم يُقَس أثرُه على الإنتاج" in item.note and "#820" in item.note


def test_0056_leaves_n082_if_the_developer_moved_it():
    _seed56_items()
    RoadmapItem.objects.filter(code="N-082").update(progress=60)
    assert _sync56.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-082").progress == 60


def test_0056_appends_notes_once_without_touching_status_or_progress():
    _seed56_items()
    assert set(_sync56.sync_notes(RoadmapItem)) == {"N-050", "N-069"}
    assert _sync56.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-050"].status, by["N-050"].progress) == ("doing", 75)
    assert (by["N-069"].status, by["N-069"].progress) == ("done", 100)
    assert "#824" in by["N-050"].note and "لا قياسَ رقميّ" in by["N-050"].note
    assert "#797" in by["N-069"].note and "11,289" in by["N-069"].note
    assert "نُشر" not in by["N-069"].note


def test_0056_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync56.forwards(_Apps56, None)
    assert RoadmapItem.objects.count() == 0
    _seed56_items()
    _sync56.forwards(_Apps56, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync56.forwards(_Apps56, None)
    assert snapshot() == first


def test_0056_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0056_sync_items_2026_10_03g").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0057: نشرُ #797 وقراءةُ 0702، وبندُ N-084 (قاعدةُ التنبيهات D-170م) ──

_sync57 = importlib.import_module("roadmap.migrations.0057_sync_items_2026_10_03h")


class _Apps57:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed57_items():
    _item("N-069", "done", 100)
    _item("SCH-23", "doing", 60)


def test_0057_appends_notes_once_without_touching_status_or_progress():
    _seed57_items()
    assert set(_sync57.sync_notes(RoadmapItem)) == {"N-069", "SCH-23"}
    assert _sync57.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-069"].status, by["N-069"].progress) == ("done", 100)
    assert (by["SCH-23"].status, by["SCH-23"].progress) == ("doing", 60)
    assert "#797 نُشر" in by["N-069"].note and "11,289" in by["N-069"].note
    assert "لا اتّجاه" in by["N-069"].note
    assert "لقطتان فقط" in by["SCH-23"].note and "ارتباطٌ" in by["SCH-23"].note


def test_0057_creates_n084_without_overwriting_and_not_as_done():
    assert _sync57.add_new_items(RoadmapItem) == ["N-084"]
    assert _sync57.add_new_items(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="N-084")
    assert (item.status, item.progress, item.pr) == ("doing", 50, "#826")
    assert "بلا شيفرةٍ" in item.note and "اشتقاقٌ" in item.note
    assert len(item.date_basis) <= 120


def test_0057_leaves_an_existing_n084_untouched():
    _item("N-084", "done", 100)
    assert _sync57.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-084").progress == 100


def test_0057_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync57.forwards(_Apps57, None)
    assert RoadmapItem.objects.count() == 0
    _seed57_items()
    _sync57.forwards(_Apps57, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync57.forwards(_Apps57, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code="N-084").count() == 1


def test_0057_orders_new_item_after_0055s_last_slot():
    assert {row[0]: row[-1] for row in _sync57.NEW_ITEMS} == {"N-084": 812}


def test_0057_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0057_sync_items_2026_10_03h").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0058: نشرُ #830 و#831 و#829 و#832، واندماجُ #833 و#834 بلا نشر ──

_sync58 = importlib.import_module("roadmap.migrations.0058_sync_items_2026_10_03i")


class _Apps58:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed58_items():
    _item("N-083", "doing", 25)
    _item("SCH-25", "doing", 60)


def test_0058_appends_notes_once_without_touching_status_or_progress():
    _seed58_items()
    assert set(_sync58.sync_notes(RoadmapItem)) == {"N-083", "SCH-25"}
    assert _sync58.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-083"].status, by["N-083"].progress) == ("doing", 25)
    assert (by["SCH-25"].status, by["SCH-25"].progress) == ("doing", 60)
    assert "#830" in by["N-083"].note and "لم يُعِد" not in by["N-083"].note
    assert "#831" in by["SCH-25"].note and "1 من 72" not in by["SCH-25"].note
    assert "واحدٌ من 72" in by["SCH-25"].note and "0403" in by["SCH-25"].note
    assert "D-172م" in by["SCH-25"].note and "D-175م" in by["SCH-25"].note


def test_0058_creates_new_items_with_n086_closed_by_publish_and_n087_still_doing():
    assert set(_sync58.add_new_items(RoadmapItem)) == {"N-085", "N-086", "N-087"}
    assert _sync58.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert by["N-085"].pr == "#829 #832"
    assert (by["N-086"].status, by["N-086"].progress) == ("done", 100)
    assert "نُشر a9d1c17" in by["N-086"].note and "غيرُ مقيس" in by["N-086"].note
    assert by["N-087"].status == "doing" and by["N-087"].progress < 100
    assert "ولم يُنشر" in by["N-087"].note
    assert all(len(i.date_basis) <= 120 for i in by.values())


def test_0058_leaves_existing_new_items_untouched():
    _item("N-086", "done", 100)
    assert "N-086" not in _sync58.add_new_items(RoadmapItem)
    assert RoadmapItem.objects.get(code="N-086").progress == 100


def test_0058_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync58.forwards(_Apps58, None)
    assert RoadmapItem.objects.count() == 0
    _seed58_items()
    _sync58.forwards(_Apps58, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync58.forwards(_Apps58, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["N-085", "N-086", "N-087"]).count() == 3


def test_0058_orders_new_items_after_0057s_last_slot():
    orders = {row[0]: row[-1] for row in _sync58.NEW_ITEMS}
    assert orders == {"N-085": 813, "N-086": 814, "N-087": 815}


def test_0058_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0058_sync_items_2026_10_03i").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0059: تقدّمُ N-087 بنشر #833 بلا إغلاق، وقياسُ 0702 على N-086 ──

_sync59 = importlib.import_module("roadmap.migrations.0059_sync_items_2026_10_03j")


class _Apps59:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed59_items():
    _item("N-087", "doing", 80)
    _item("N-086", "done", 100)


def test_0059_advances_n087_without_closing_it_and_is_idempotent():
    _seed59_items()
    assert _sync59.sync(RoadmapItem) == ["N-087"]
    assert _sync59.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="N-087")
    assert (item.status, item.progress) == ("doing", 90)
    assert "لم يُقَس" in item.note and "فلا done" in item.note and "0406" in item.note


def test_0059_leaves_n087_if_the_developer_moved_it():
    _seed59_items()
    RoadmapItem.objects.filter(code="N-087").update(progress=95)
    assert _sync59.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-087").progress == 95


def test_0059_appends_the_0702_note_once_without_touching_status_or_progress():
    _seed59_items()
    assert _sync59.sync_notes(RoadmapItem) == ["N-086"]
    assert _sync59.sync_notes(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="N-086")
    assert (item.status, item.progress) == ("done", 100)
    assert "11,336" in item.note and "18.7" in item.note and "غيرُ معروف" in item.note


def test_0059_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync59.forwards(_Apps59, None)
    assert RoadmapItem.objects.count() == 0
    _seed59_items()
    _sync59.forwards(_Apps59, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync59.forwards(_Apps59, None)
    assert snapshot() == first


def test_0059_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0059_sync_items_2026_10_03j").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0060: نشرُ #839 و#838 و#841، واندماجُ #842 بلا نشر، وبندُ N-088 ──

_sync60 = importlib.import_module("roadmap.migrations.0060_sync_items_2026_10_03k")


class _Apps60:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed60_items():
    _item("N-083", "doing", 25)
    _item("N-050", "doing", 75)
    _item("N-086", "done", 100)
    _item("N-087", "doing", 90)
    _item("SCH-22", "doing", 15)


def test_0060_appends_notes_once_without_touching_status_or_progress():
    _seed60_items()
    assert set(_sync60.sync_notes(RoadmapItem)) == {"N-083", "N-050", "N-086", "N-087", "SCH-22"}
    assert _sync60.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert [
        (by[c].status, by[c].progress) for c in ("N-083", "N-050", "N-086", "N-087", "SCH-22")
    ] == [
        ("doing", 25),
        ("doing", 75),
        ("done", 100),
        ("doing", 90),
        ("doing", 15),
    ]
    assert "#839" in by["N-083"].note and "لم يُقَس" in by["N-083"].note
    assert "#842" in by["N-050"].note and "لم يُنشر بعدُ" in by["N-050"].note
    assert "#838" in by["N-086"].note and "التوليد التالي فقط" in by["N-086"].note
    assert "11,386" in by["N-087"].note and "لم يُقَس" in by["N-087"].note
    assert "لا الإنتاج" in by["SCH-22"].note and "V2-S1" in by["SCH-22"].note


def test_0060_does_not_call_the_unpublished_842_published():
    note = dict(_sync60.NOTES)["N-050"]
    assert "مدموجٌ ولم يُنشر" in note and "نُشر #842" not in note


def test_0060_creates_n088_closed_by_publish_without_overwriting():
    assert _sync60.add_new_items(RoadmapItem) == ["N-088"]
    assert _sync60.add_new_items(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="N-088")
    assert (item.status, item.progress, item.pr) == ("done", 100, "#841")
    assert "حدّان يبقيان بإفادة جلسة التنفيذ" in item.note and "لم يُتحقَّق من نصّ 0105" in item.note
    assert len(item.date_basis) <= 120


def test_0060_leaves_an_existing_n088_untouched():
    _item("N-088", "doing", 50)
    assert _sync60.add_new_items(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-088").progress == 50


def test_0060_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync60.forwards(_Apps60, None)
    assert RoadmapItem.objects.count() == 0
    _seed60_items()
    _sync60.forwards(_Apps60, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync60.forwards(_Apps60, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code="N-088").count() == 1


def test_0060_orders_new_item_after_0058s_last_slot():
    assert {row[0]: row[-1] for row in _sync60.NEW_ITEMS} == {"N-088": 816}


def test_0060_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0060_sync_items_2026_10_03k").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0061: نشرُ #842، وتصحيحُ تفسير فرق عدّ الاختبارات، واندماجُ #840 بلا نشر ──

_sync61 = importlib.import_module("roadmap.migrations.0061_sync_items_2026_10_04")


class _Apps61:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed61_items():
    _item("N-050", "doing", 75)
    _item("N-069", "done", 100)
    _item("N-087", "doing", 90)


def test_0061_appends_notes_once_without_touching_status_or_progress():
    _seed61_items()
    assert set(_sync61.sync_notes(RoadmapItem)) == {"N-050", "N-069", "N-087"}
    assert _sync61.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert [(by[c].status, by[c].progress) for c in ("N-050", "N-069", "N-087")] == [
        ("doing", 75),
        ("done", 100),
        ("doing", 90),
    ]
    assert "#842 نُشر 461e6db" in by["N-050"].note and "لم يُقَس" in by["N-050"].note
    assert "9,965" in by["N-069"].note and "11,394" in by["N-069"].note
    assert "11,443" in by["N-069"].note and "على 3ebbc2ef" in by["N-069"].note
    assert "عند المطوّرين" in by["N-069"].note and "14.2–15.5" in by["N-069"].note
    assert "لم يُتحقَّق منه" in by["N-069"].note and "1,429" in by["N-069"].note
    assert "#840" in by["N-087"].note and "مدموجٌ ولم يُنشر" in by["N-087"].note


def test_0061_adds_to_the_earlier_notes_instead_of_rewriting_them():
    _item("N-050", "doing", 75, note="[2026-10-03] مدموجٌ ولم يُنشر (سابقة)")
    _sync61.sync_notes(RoadmapItem)
    note = RoadmapItem.objects.get(code="N-050").note
    assert note.startswith("[2026-10-03] مدموجٌ ولم يُنشر (سابقة)")
    assert "#842 نُشر 461e6db" in note


def test_0061_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync61.forwards(_Apps61, None)
    assert RoadmapItem.objects.count() == 0
    _seed61_items()
    _sync61.forwards(_Apps61, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync61.forwards(_Apps61, None)
    assert snapshot() == first


def test_0061_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0061_sync_items_2026_10_04").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0062: نشرُ #845 و#846 و#847 و#849، وتصحيحُ N-087 بنشر #840 ──

_sync62 = importlib.import_module("roadmap.migrations.0062_sync_items_2026_10_04b")


class _Apps62:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed62_items():
    _item("N-087", "doing", 90)
    _item("QCC-10", "doing", 50)
    _item("SCH-22", "doing", 15)


def test_0062_appends_notes_once_without_touching_status_or_progress():
    _seed62_items()
    assert set(_sync62.sync_notes(RoadmapItem)) == {"N-087", "QCC-10", "SCH-22"}
    assert _sync62.sync_notes(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert [(by[c].status, by[c].progress) for c in ("N-087", "QCC-10", "SCH-22")] == [
        ("doing", 90),
        ("doing", 50),
        ("doing", 15),
    ]
    assert "#840 نُشر 91d3f1c" in by["N-087"].note and "لم يُقَس بعد" in by["N-087"].note
    assert "235" in by["QCC-10"].note and "لم يُقَس" in by["QCC-10"].note
    sch = by["SCH-22"].note
    assert "#845" in sch and "#846" in sch and "D-174م" in sch
    assert "+120.3MB" in sch and "42 حصّةً" in sch and "لا تغيّرَ في الحالة" in sch
    assert "على فرع 0402" in sch and "1,217" in sch and "0.6–0.8" in sch


def test_0062_creates_n090_done_and_leaves_an_existing_n089_untouched():
    _item("N-089", "doing", 40)
    assert _sync62.add_new_items(RoadmapItem) == ["N-090"]
    assert _sync62.add_new_items(RoadmapItem) == []
    by = {i.code: i for i in RoadmapItem.objects.all()}
    assert (by["N-089"].status, by["N-089"].progress) == ("doing", 40)
    assert (by["N-090"].status, by["N-090"].progress, by["N-090"].pr) == ("done", 100, "#849")
    assert all(len(i.date_basis) <= 120 for i in by.values())


def test_0062_new_items_declare_the_new_rows_and_keep_the_security_item_neutral():
    rows = {row[0]: row for row in _sync62.NEW_ITEMS}
    assert rows["N-089"][6:8] == ("doing", 80) and "W-20261004-009" in rows["N-089"][15]
    assert rows["N-090"][6:8] == ("done", 100)
    neutral = " ".join(str(x) for x in rows["N-090"])
    for word in ("icontains", "تخمين", "ثغرة", "استغلال"):
        assert word not in neutral


def test_0062_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync62.forwards(_Apps62, None)
    assert RoadmapItem.objects.count() == 0
    _seed62_items()
    _sync62.forwards(_Apps62, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync62.forwards(_Apps62, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code__in=["N-089", "N-090"]).count() == 2


def test_0062_orders_new_items_after_0060s_last_slot():
    assert {row[0]: row[-1] for row in _sync62.NEW_ITEMS} == {"N-089": 817, "N-090": 818}


def test_0062_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0062_sync_items_2026_10_04b").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
        "icontains",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0063: نشرُ #848 و#851، وبندُ N-091 ──

_sync63 = importlib.import_module("roadmap.migrations.0063_sync_items_2026_10_04c")


class _Apps63:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _seed63_items():
    _item("N-085", "doing", 40)
    _item("N-090", "done", 100)


def test_0063_advances_n085_only_from_its_expected_state_and_never_closes_it():
    _seed63_items()
    assert _sync63.sync(RoadmapItem) == ["N-085"]
    assert _sync63.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="N-085")
    assert (item.status, item.progress) == ("doing", 55)
    assert "#848" in item.pr and "اشتقاقٌ" in item.note
    assert "get_specialist_social_ctx" in item.note and "فالبندُ لا يُغلق" in item.note
    assert "72" in item.note and "196" in item.note
    assert "11,564" in item.note and "14.0–14.6" in item.note


def test_0063_leaves_n085_if_the_developer_moved_it():
    _seed63_items()
    RoadmapItem.objects.filter(code="N-085").update(progress=70)
    assert _sync63.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-085").progress == 70


def test_0063_appends_the_n090_note_once_without_touching_state():
    _seed63_items()
    assert _sync63.sync_notes(RoadmapItem) == ["N-090"]
    assert _sync63.sync_notes(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="N-090")
    assert (item.status, item.progress) == ("done", 100)
    assert "N-091" in item.note and "#851" in item.note
    assert "0105" not in item.note


def test_0063_creates_n091_neutral_and_without_naming_roles_or_overwriting():
    assert _sync63.add_new_items(RoadmapItem) == ["N-091"]
    assert _sync63.add_new_items(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="N-091")
    assert (item.status, item.progress, item.pr) == ("done", 100, "#851")
    assert "D-192م" in item.note and "لا أعدّه تأكيداً مباشراً" in item.note
    text = " ".join(str(x) for x in _sync63.NEW_ITEMS[0])
    for word in ("المندوب", "أمين المخزن", "محضّر", "مشرف المقصف"):
        assert word not in text
    assert "0105" not in text.replace("حكمُ 0105", "")


def test_0063_forwards_is_a_noop_on_an_empty_database_and_idempotent_after():
    _sync63.forwards(_Apps63, None)
    assert RoadmapItem.objects.count() == 0
    _seed63_items()
    _sync63.forwards(_Apps63, None)

    def snapshot():
        return list(
            RoadmapItem.objects.order_by("code").values_list(
                "code", "status", "progress", "pr", "note"
            )
        )

    first = snapshot()
    _sync63.forwards(_Apps63, None)
    assert snapshot() == first
    assert RoadmapItem.objects.filter(code="N-091").count() == 1


def test_0063_orders_new_item_after_0062s_last_slot():
    assert {row[0]: row[-1] for row in _sync63.NEW_ITEMS} == {"N-091": 819}


def test_0063_publishes_nothing_a_public_repo_must_not_say():
    import re

    origin = importlib.util.find_spec("roadmap.migrations.0063_sync_items_2026_10_04c").origin
    with open(origin, encoding="utf-8") as f:
        body = f.read()
    banned = (
        "aaaa",
        ".zip",
        "FERNET",
        "artifact",
        "Security Summary",
        "بصمات",
        "الحادثة",
        "قيد التقييم",
        "wave2",
        "archive/",
        "كلمة المرور",
        "كلمة مرور",
        "Temp@",
        "مرض",
        "C:/",
        "localhost",
        "up.railway.app",
        "railway ssh",
        "run_prod",
        "icontains",
    )
    assert [term for term in banned if term in body] == []
    assert not re.search(r"\b\d{11}\b", body)
    assert not re.search(r"\b[0-9a-f]{40}\b", body)


# ── 0094: مطابقةُ البنود غير المغلقة مع الواقع (2026-11-26) ──

_sync94 = importlib.import_module("roadmap.migrations.0094_sync_verification_2026_11_26")


class _Apps94:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _seed94():
    """كلُّ بندٍ في الجدول بحالته وتقدّمه المتوقَّعَين."""
    for code, old_status, old_progress, *_rest in _sync94.rows():
        _item(code, old_status, old_progress, note="قديمة", gate="بوّابةٌ قائمة")


def _snapshot94():
    return list(
        RoadmapItem.objects.order_by("code").values_list(
            "code", "status", "progress", "note", "pr", "gate", "title", "start_date", "end_date"
        )
    )


def test_0094_table_has_112_unique_rows_and_45_closures():
    rows = _sync94.rows()
    assert len(rows) == len({r[0] for r in rows}) == 112
    closures = [r for r in rows if r[3] == "done"]
    assert len(closures) == 45
    assert all(r[4] == 100 for r in closures)
    assert {r[3] for r in rows} <= {"todo", "doing", "done", "deferred"}


def test_0094_applies_every_row_without_touching_gate_dates_title_or_creating():
    _seed94()
    _sync94.forwards(_Apps94, None)
    assert RoadmapItem.objects.count() == 112
    for code, _old_status, _old_progress, status, progress, pr, note in _sync94.rows():
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.pr) == (status, progress, pr), code
        assert item.note == f"قديمة\n[2026-11-26] {note}", code
        assert (item.gate, item.title) == ("بوّابةٌ قائمة", "عنوان"), code
        assert (item.start_date, item.end_date) == (None, None), code


def test_0094_second_run_changes_nothing():
    _seed94()
    _sync94.forwards(_Apps94, None)
    before = _snapshot94()
    assert _sync94.sync(RoadmapItem) == []
    assert _snapshot94() == before


def test_0094_leaves_items_whose_status_or_progress_moved():
    _item("U-08", "doing", 0)
    _item("SCH-21", "doing", 55)
    _item("OWN-06", "todo", 0, pr="#1")
    assert _sync94.sync(RoadmapItem) == ["OWN-06"]
    assert RoadmapItem.objects.get(code="U-08").note == ""
    moved = RoadmapItem.objects.get(code="SCH-21")
    assert (moved.status, moved.progress, moved.note, moved.pr) == ("doing", 55, "", "")
    assert RoadmapItem.objects.get(code="OWN-06").pr == "#1"


def test_0094_does_not_repeat_a_note_already_written():
    note = next(r[6] for r in _sync94.rows() if r[0] == "N-175")
    _item("N-175", "doing", 0, note=f"[2026-11-26] {note}")
    assert _sync94.sync(RoadmapItem) == []


def test_0094_empty_database_stays_empty_and_no_decision_or_kpi_is_written():
    _sync94.forwards(_Apps94, None)
    assert RoadmapItem.objects.count() == 0
    _seed94()
    _sync94.forwards(_Apps94, None)
    assert not RoadmapDecision.objects.exists()
    assert not RoadmapKpi.objects.exists()


def test_0094_publishes_nothing_a_public_repo_must_not_say():
    import re

    text = f"{_sync94.__doc__} {_sync94.rows()}"
    for bad in ("C:/", "C:\\", "D:\\", "localhost", "railway.app", "@", "8011"):
        assert bad not in text
    assert not re.search(r"\d{11}|\b[0-9a-f]{40}\b", text)
    assert _sync94.Migration.dependencies == [("roadmap", "0093_sync_backlog_2026_11_26")]


# ── 0095: تسجيلُ قرارات المالك على الخارطة (2026-11-27) ──

_sync95 = importlib.import_module("roadmap.migrations.0095_sync_owner_decisions_2026_11_27")


class _Apps95:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _seed95():
    """كلُّ بندٍ في الجدول بحالته وتقدّمه المتوقَّعَين."""
    for code, old_status, old_progress, *_rest in _sync95.rows():
        _item(code, old_status, old_progress, note="قديمة", gate="بوّابةٌ قائمة")


def _snapshot95():
    return list(
        RoadmapItem.objects.order_by("code").values_list(
            "code", "status", "progress", "note", "pr", "gate", "title", "start_date", "end_date"
        )
    )


def test_0095_table_has_27_unique_rows_two_closures_sixteen_deferrals_nine_notes():
    rows = _sync95.rows()
    codes = [r[0] for r in rows]
    assert len(rows) == 27
    assert len(set(codes)) == 27
    assert sum(r[3] == "done" for r in rows) == 2
    assert sum(r[3] == "deferred" and r[1] != "deferred" for r in rows) == 16
    assert sum(r[3] == "deferred" and r[1] == "deferred" for r in rows) == 2
    assert sum(r[3] in {"todo", "doing"} and r[1] == r[3] for r in rows) == 7
    assert {r[3] for r in rows} <= {"todo", "doing", "done", "deferred"}


def test_0095_closures_carry_their_request_numbers():
    closures = {r[0]: r for r in _sync95.rows() if r[3] == "done"}
    assert set(closures) == {"QCC-05", "N-143"}
    assert closures["QCC-05"][4] == 100 and closures["QCC-05"][5] == "#702"
    assert closures["N-143"][4] == 100 and closures["N-143"][5] == "#1068"


def test_0095_applies_every_row_without_touching_gate_dates_title_or_creating():
    _seed95()
    _sync95.forwards(_Apps95, None)
    assert RoadmapItem.objects.count() == 27
    for code, _old_status, _old_progress, status, progress, pr, note in _sync95.rows():
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.pr) == (status, progress, pr), code
        assert item.note == f"قديمة\n[2026-11-27] {note}", code
        assert (item.gate, item.title) == ("بوّابةٌ قائمة", "عنوان"), code
        assert (item.start_date, item.end_date) == (None, None), code


def test_0095_second_run_changes_nothing():
    _seed95()
    _sync95.forwards(_Apps95, None)
    before = _snapshot95()
    assert _sync95.sync(RoadmapItem) == []
    assert _snapshot95() == before


def test_0095_leaves_items_whose_status_or_progress_moved():
    _item("MAE-02", "doing", 40)
    _item("QCC-05", "todo", 0)
    _item("N-042", "doing", 83, pr="#9")
    assert _sync95.sync(RoadmapItem) == ["N-042"]
    moved = RoadmapItem.objects.get(code="MAE-02")
    assert (moved.status, moved.progress, moved.note) == ("doing", 40, "")
    assert RoadmapItem.objects.get(code="QCC-05").status == "todo"
    assert RoadmapItem.objects.get(code="N-042").pr == "#9"


def test_0095_does_not_repeat_a_note_already_written():
    note = next(r[6] for r in _sync95.rows() if r[0] == "N-099")
    _item("N-099", "doing", 50, note=f"[2026-11-27] {note}")
    assert _sync95.sync(RoadmapItem) == []


def test_0095_adds_the_request_number_once_and_keeps_existing_ones():
    _item("N-143", "doing", 90, pr="#1000")
    _sync95.sync(RoadmapItem)
    _item("QCC-05", "doing", 0, pr="#702")
    _sync95.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="N-143").pr == "#1000 #1068"
    assert RoadmapItem.objects.get(code="QCC-05").pr == "#702"


def test_0095_empty_database_stays_empty_and_no_decision_or_kpi_is_written():
    _sync95.forwards(_Apps95, None)
    assert RoadmapItem.objects.count() == 0
    _seed95()
    _sync95.forwards(_Apps95, None)
    assert not RoadmapDecision.objects.exists()
    assert not RoadmapKpi.objects.exists()


def test_0095_publishes_nothing_a_public_repo_must_not_say():
    import re

    text = f"{_sync95.__doc__} {_sync95.rows()}"
    for bad in ("C:/", "C:\\", "D:\\", "localhost", "railway.app", "@", "8011"):
        assert bad not in text
    assert not re.search(r"\d{11}|\b[0-9a-f]{40}\b", text)
    assert _sync95.Migration.dependencies == [("roadmap", "0094_sync_verification_2026_11_26")]


# ── 0096: تسجيلُ U-11 «جزئيًّا» بعد نشر المرحلة 1 (طلب #1527، 2026-11-27) ──

_sync96 = importlib.import_module("roadmap.migrations.0096_sync_u11_2026_11_27")


class _Apps96:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _snapshot96():
    return list(
        RoadmapItem.objects.order_by("code").values_list(
            "code", "status", "progress", "note", "pr", "gate", "title", "start_date", "end_date"
        )
    )


def test_0096_u11_moves_from_todo_10_to_doing_60_with_note_and_pr():
    _item("U-11", "todo", 10, note="قديمة", gate="بوّابةٌ قائمة")
    _sync96.forwards(_Apps96, None)
    item = RoadmapItem.objects.get(code="U-11")
    assert (item.status, item.progress, item.pr) == ("doing", 60, "#1527")
    assert item.note == f"قديمة\n[2026-11-27] {_sync96.NOTE}"
    assert (item.gate, item.title) == ("بوّابةٌ قائمة", "عنوان")
    assert (item.start_date, item.end_date) == (None, None)


def test_0096_note_is_the_owner_literal_sentence():
    assert _sync96.NOTE == (
        "المرحلة 1 منشورة: المحو يجهّل السجل الأكاديمي ولا يحذفه. "
        "يبقى التوقيع المزدوج (المدير ومسؤول حماية البيانات)."
    )


def test_0096_second_run_changes_nothing_and_does_not_repeat_note():
    _item("U-11", "todo", 10, note="قديمة")
    assert _sync96.sync(RoadmapItem) is True
    before = _snapshot96()
    assert _sync96.sync(RoadmapItem) is False
    _sync96.forwards(_Apps96, None)
    assert _snapshot96() == before
    assert RoadmapItem.objects.get(code="U-11").note.count("المرحلة 1 منشورة") == 1


def test_0096_leaves_u11_when_status_or_progress_moved():
    _item("U-11", "doing", 10, note="قديمة")
    assert _sync96.sync(RoadmapItem) is False
    item = RoadmapItem.objects.get(code="U-11")
    assert (item.status, item.progress, item.note, item.pr) == ("doing", 10, "قديمة", "")
    RoadmapItem.objects.filter(code="U-11").update(status="todo", progress=0)
    assert _sync96.sync(RoadmapItem) is False
    assert RoadmapItem.objects.get(code="U-11").progress == 0


def test_0096_leaves_other_items_untouched():
    _item("N-042", "doing", 83, note="قديمة", pr="#9")
    _item("U-11", "todo", 10)
    _sync96.forwards(_Apps96, None)
    other = RoadmapItem.objects.get(code="N-042")
    assert (other.status, other.progress, other.note, other.pr) == ("doing", 83, "قديمة", "#9")


def test_0096_keeps_existing_pr_numbers_and_adds_the_request_once():
    _item("U-11", "todo", 10, pr="#1000")
    _sync96.forwards(_Apps96, None)
    assert RoadmapItem.objects.get(code="U-11").pr == "#1000 #1527"
    # إعادةُ البند إلى حالته المتوقَّعة دون ملاحظة: الطلبُ يبقى مرّةً واحدة.
    RoadmapItem.objects.filter(code="U-11").update(status="todo", progress=10, note="")
    _sync96.forwards(_Apps96, None)
    assert RoadmapItem.objects.get(code="U-11").pr == "#1000 #1527"


def test_0096_empty_database_stays_empty_and_creates_no_item():
    _sync96.forwards(_Apps96, None)
    assert RoadmapItem.objects.count() == 0
    assert not RoadmapDecision.objects.exists()
    assert not RoadmapKpi.objects.exists()


def test_0096_publishes_nothing_a_public_repo_must_not_say():
    import re

    text = f"{_sync96.__doc__} {_sync96.NOTE} {_sync96.PR}"
    for bad in ("C:/", "C:\\", "D:\\", "localhost", "railway.app", "@", "8011"):
        assert bad not in text
    assert not re.search(r"\d{11}|\b[0-9a-f]{40}\b", text)
    assert _sync96.Migration.dependencies == [("roadmap", "0095_sync_owner_decisions_2026_11_27")]


# ── 0097: تسجيلُ U-09 «منجزًا» بعد نشر القنوات الخارجية (طلب #1529، 2026-11-27) ──

_sync97 = importlib.import_module("roadmap.migrations.0097_sync_u09_2026_11_27")


class _Apps97:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _snapshot97():
    return list(
        RoadmapItem.objects.order_by("code").values_list(
            "code", "status", "progress", "note", "pr", "gate", "title", "start_date", "end_date"
        )
    )


def test_0097_u09_moves_from_todo_0_to_done_100_with_note_and_pr():
    _item("U-09", "todo", 0, note="قديمة", gate="بوّابةٌ قائمة")
    _sync97.forwards(_Apps97, None)
    item = RoadmapItem.objects.get(code="U-09")
    assert (item.status, item.progress, item.pr) == ("done", 100, "#1529")
    assert item.note == f"قديمة\n[2026-11-27] {_sync97.NOTE}"
    assert (item.gate, item.title) == ("بوّابةٌ قائمة", "عنوان")
    assert (item.start_date, item.end_date) == (None, None)


def test_0097_note_is_the_owner_literal_sentence():
    assert _sync97.NOTE == "منشور: القنوات الخارجية لولي الأمر بنص محايد، والتفاصيل داخل المنصّة."


def test_0097_second_run_changes_nothing_and_does_not_repeat_note():
    _item("U-09", "todo", 0, note="قديمة")
    assert _sync97.sync(RoadmapItem) is True
    before = _snapshot97()
    assert _sync97.sync(RoadmapItem) is False
    _sync97.forwards(_Apps97, None)
    assert _snapshot97() == before
    assert RoadmapItem.objects.get(code="U-09").note.count("القنوات الخارجية لولي الأمر") == 1


def test_0097_leaves_u09_when_status_or_progress_moved():
    _item("U-09", "doing", 0, note="قديمة")
    assert _sync97.sync(RoadmapItem) is False
    item = RoadmapItem.objects.get(code="U-09")
    assert (item.status, item.progress, item.note, item.pr) == ("doing", 0, "قديمة", "")
    RoadmapItem.objects.filter(code="U-09").update(status="todo", progress=10)
    assert _sync97.sync(RoadmapItem) is False
    assert RoadmapItem.objects.get(code="U-09").progress == 10


def test_0097_leaves_other_items_untouched():
    _item("U-11", "doing", 60, note="قديمة", pr="#1527")
    _item("U-09", "todo", 0)
    _sync97.forwards(_Apps97, None)
    other = RoadmapItem.objects.get(code="U-11")
    assert (other.status, other.progress, other.note, other.pr) == ("doing", 60, "قديمة", "#1527")


def test_0097_keeps_existing_pr_numbers_and_adds_the_request_once():
    _item("U-09", "todo", 0, pr="#1000")
    _sync97.forwards(_Apps97, None)
    assert RoadmapItem.objects.get(code="U-09").pr == "#1000 #1529"
    # إعادةُ البند إلى حالته المتوقَّعة دون ملاحظة: الطلبُ يبقى مرّةً واحدة.
    RoadmapItem.objects.filter(code="U-09").update(status="todo", progress=0, note="")
    _sync97.forwards(_Apps97, None)
    assert RoadmapItem.objects.get(code="U-09").pr == "#1000 #1529"


def test_0097_empty_database_stays_empty_and_creates_no_item():
    _sync97.forwards(_Apps97, None)
    assert RoadmapItem.objects.count() == 0
    assert not RoadmapDecision.objects.exists()
    assert not RoadmapKpi.objects.exists()


def test_0097_publishes_nothing_a_public_repo_must_not_say():
    import re

    text = f"{_sync97.__doc__} {_sync97.NOTE} {_sync97.PR}"
    for bad in ("C:/", "C:\\", "D:\\", "localhost", "railway.app", "@", "8011"):
        assert bad not in text
    assert not re.search(r"\d{11}|\b[0-9a-f]{40}\b", text)
    assert _sync97.Migration.dependencies == [("roadmap", "0096_sync_u11_2026_11_27")]


# ── 0098: تسجيلُ CLN-03 «جزئيًّا» بعد سدّ تبويب العيادة (طلب #1531، 2026-11-27) ──

_sync98 = importlib.import_module("roadmap.migrations.0098_sync_cln03_2026_11_27")


class _Apps98:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _snapshot98():
    return list(
        RoadmapItem.objects.order_by("code").values_list(
            "code", "status", "progress", "note", "pr", "gate", "title", "start_date", "end_date"
        )
    )


def test_0098_cln03_moves_from_doing_0_to_doing_30_with_note_and_pr():
    _item("CLN-03", "doing", 0, note="قديمة", gate="بوّابةٌ قائمة")
    _sync98.forwards(_Apps98, None)
    item = RoadmapItem.objects.get(code="CLN-03")
    assert (item.status, item.progress, item.pr) == ("doing", 30, "#1531")
    assert item.note == f"قديمة\n[2026-11-27] {_sync98.NOTE}"
    assert (item.gate, item.title) == ("بوّابةٌ قائمة", "عنوان")
    assert (item.start_date, item.end_date) == (None, None)


def test_0098_note_is_the_owner_literal_sentence():
    assert _sync98.NOTE == (
        "جزئي: سُدّ تبويب العيادة في ملف الطالب وواجهة الزيارات، ويبقى غيرهما. "
        "قرار المالك: لا تُعفى شاشات التشغيل من التدقيق."
    )


def test_0098_second_run_changes_nothing_and_does_not_repeat_note():
    _item("CLN-03", "doing", 0, note="قديمة")
    assert _sync98.sync(RoadmapItem) is True
    before = _snapshot98()
    assert _sync98.sync(RoadmapItem) is False
    _sync98.forwards(_Apps98, None)
    assert _snapshot98() == before
    assert RoadmapItem.objects.get(code="CLN-03").note.count("سُدّ تبويب العيادة") == 1


def test_0098_leaves_cln03_when_status_or_progress_moved():
    _item("CLN-03", "todo", 0, note="قديمة")
    assert _sync98.sync(RoadmapItem) is False
    item = RoadmapItem.objects.get(code="CLN-03")
    assert (item.status, item.progress, item.note, item.pr) == ("todo", 0, "قديمة", "")
    RoadmapItem.objects.filter(code="CLN-03").update(status="doing", progress=30)
    assert _sync98.sync(RoadmapItem) is False
    item = RoadmapItem.objects.get(code="CLN-03")
    assert (item.progress, item.note) == (30, "قديمة")


def test_0098_leaves_other_items_untouched():
    _item("CLN-02", "doing", 0, note="قديمة", pr="#1000")
    _item("CLN-03", "doing", 0)
    _sync98.forwards(_Apps98, None)
    other = RoadmapItem.objects.get(code="CLN-02")
    assert (other.status, other.progress, other.note, other.pr) == ("doing", 0, "قديمة", "#1000")


def test_0098_keeps_existing_pr_numbers_and_adds_the_request_once():
    _item("CLN-03", "doing", 0, pr="#1000")
    _sync98.forwards(_Apps98, None)
    assert RoadmapItem.objects.get(code="CLN-03").pr == "#1000 #1531"
    # إعادةُ البند إلى حالته المتوقَّعة دون ملاحظة: الطلبُ يبقى مرّةً واحدة.
    RoadmapItem.objects.filter(code="CLN-03").update(status="doing", progress=0, note="")
    _sync98.forwards(_Apps98, None)
    assert RoadmapItem.objects.get(code="CLN-03").pr == "#1000 #1531"


def test_0098_empty_database_stays_empty_and_creates_no_item():
    _sync98.forwards(_Apps98, None)
    assert RoadmapItem.objects.count() == 0
    assert not RoadmapDecision.objects.exists()
    assert not RoadmapKpi.objects.exists()


def test_0098_publishes_nothing_a_public_repo_must_not_say():
    import re

    text = f"{_sync98.__doc__} {_sync98.NOTE} {_sync98.PR}"
    for bad in ("C:/", "C:\\", "D:\\", "localhost", "railway.app", "@", "8011"):
        assert bad not in text
    assert not re.search(r"\d{11}|\b[0-9a-f]{40}\b", text)
    assert _sync98.Migration.dependencies == [("roadmap", "0097_sync_u09_2026_11_27")]


# ── 0099: تسجيلُ CLN-03 «منجزًا» بعد تدقيق فتح البيانات الصحية (طلب المالك، 2026-11-27) ──

_sync99 = importlib.import_module("roadmap.migrations.0099_sync_cln03_done_2026_11_27")


class _Apps99:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _snapshot99():
    return list(
        RoadmapItem.objects.order_by("code").values_list(
            "code", "status", "progress", "note", "pr", "gate", "title", "start_date", "end_date"
        )
    )


def test_0099_cln03_moves_from_doing_30_to_done_100_with_note_and_prs():
    _item("CLN-03", "doing", 30, note="قديمة", pr="#1531", gate="بوّابةٌ قائمة")
    _sync99.forwards(_Apps99, None)
    item = RoadmapItem.objects.get(code="CLN-03")
    assert (item.status, item.progress) == ("done", 100)
    assert item.pr == "#1531 #1532 #1534 #1535 #1536 #1537 #1538 #1539"
    assert item.note == f"قديمة\n[2026-11-27] {_sync99.NOTE}"
    assert (item.gate, item.title) == ("بوّابةٌ قائمة", "عنوان")
    assert (item.start_date, item.end_date) == (None, None)


def test_0099_note_is_the_owner_literal_sentence():
    assert _sync99.NOTE == (
        "منجز: يسجَّل في التدقيق فتح البيانات الصحية في شاشات المنصة وطباعتها وواجهاتها ولوحة الإدارة، "
        "وشاشات التشغيل المتكررة بالدمج اليومي بالطالب."
    )


def test_0099_does_not_repeat_existing_prs():
    _item("CLN-03", "doing", 30, pr="#1532 #1531")
    _sync99.forwards(_Apps99, None)
    pr = RoadmapItem.objects.get(code="CLN-03").pr
    assert pr.split().count("#1532") == 1 and pr.split().count("#1539") == 1
    assert pr.split()[:2] == ["#1532", "#1531"]


def test_0099_second_run_changes_nothing_and_does_not_repeat_note():
    _item("CLN-03", "doing", 30, note="قديمة")
    assert _sync99.sync(RoadmapItem) is True
    before = _snapshot99()
    assert _sync99.sync(RoadmapItem) is False
    _sync99.forwards(_Apps99, None)
    assert _snapshot99() == before
    assert RoadmapItem.objects.get(code="CLN-03").note.count("يسجَّل في التدقيق") == 1


def test_0099_leaves_cln03_when_status_or_progress_differs():
    _item("CLN-03", "doing", 0, note="قديمة")
    assert _sync99.sync(RoadmapItem) is False
    item = RoadmapItem.objects.get(code="CLN-03")
    assert (item.status, item.progress, item.note, item.pr) == ("doing", 0, "قديمة", "")
    RoadmapItem.objects.filter(code="CLN-03").update(status="todo", progress=30)
    assert _sync99.sync(RoadmapItem) is False
    assert RoadmapItem.objects.get(code="CLN-03").status == "todo"


def test_0099_leaves_other_items_untouched():
    _item("CLN-02", "doing", 30, note="قديمة", pr="#1000")
    _item("CLN-03", "doing", 0)
    _sync99.forwards(_Apps99, None)
    other = RoadmapItem.objects.get(code="CLN-02")
    assert (other.status, other.progress, other.note, other.pr) == ("doing", 30, "قديمة", "#1000")


def test_0099_empty_database_stays_empty_and_creates_no_item():
    _sync99.forwards(_Apps99, None)
    assert RoadmapItem.objects.count() == 0
    assert not RoadmapDecision.objects.exists()
    assert not RoadmapKpi.objects.exists()


def test_0099_publishes_nothing_a_public_repo_must_not_say():
    import re

    text = f"{_sync99.__doc__} {_sync99.NOTE} {' '.join(_sync99.PRS)}"
    for bad in ("C:/", "C:\\", "D:\\", "localhost", "railway.app", "@", "8011"):
        assert bad not in text
    assert not re.search(r"\d{11}|\b[0-9a-f]{40}\b", text)
    assert _sync99.Migration.dependencies == [("roadmap", "0098_sync_cln03_2026_11_27")]


# ── 0100: تسجيلُ U-11 «منجزًا» بعد نشر المرحلة 2 (طلب المالك، 2026-11-28) ──

_sync100 = importlib.import_module("roadmap.migrations.0100_sync_u11_done_2026_11_28")


class _Apps100:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _snapshot100():
    return list(
        RoadmapItem.objects.order_by("code").values_list(
            "code", "status", "progress", "note", "pr", "gate", "title", "start_date", "end_date"
        )
    )


def test_0100_u11_moves_from_doing_60_to_done_100_with_note_and_prs():
    _item("U-11", "doing", 60, note="قديمة", pr="#1527", gate="بوّابةٌ قائمة")
    _sync100.forwards(_Apps100, None)
    item = RoadmapItem.objects.get(code="U-11")
    assert (item.status, item.progress) == ("done", 100)
    assert item.pr == "#1527 #1541 #1544"
    assert item.note == f"قديمة\n[2026-11-28] {_sync100.NOTE}"
    assert (item.gate, item.title) == ("بوّابةٌ قائمة", "عنوان")
    assert (item.start_date, item.end_date) == (None, None)


def test_0100_note_is_the_owner_literal_sentence():
    assert _sync100.NOTE == (
        "منجز: المرحلة 2 منشورة: لا ينفَّذ محو بيانات الطالب إلا بتوقيعين أحدهما لمسؤول حماية البيانات، "
        "وله شاشة توقيع وإشعار."
    )


def test_0100_does_not_repeat_existing_prs():
    _item("U-11", "doing", 60, pr="#1544 #1541")
    _sync100.forwards(_Apps100, None)
    pr = RoadmapItem.objects.get(code="U-11").pr
    assert pr.split() == ["#1544", "#1541"]


def test_0100_second_run_changes_nothing_and_does_not_repeat_note():
    _item("U-11", "doing", 60, note="قديمة")
    assert _sync100.sync(RoadmapItem) is True
    before = _snapshot100()
    assert _sync100.sync(RoadmapItem) is False
    _sync100.forwards(_Apps100, None)
    assert _snapshot100() == before
    assert RoadmapItem.objects.get(code="U-11").note.count("لا ينفَّذ محو بيانات الطالب") == 1


def test_0100_leaves_u11_when_status_or_progress_differs():
    _item("U-11", "doing", 50, note="قديمة")
    assert _sync100.sync(RoadmapItem) is False
    item = RoadmapItem.objects.get(code="U-11")
    assert (item.status, item.progress, item.note, item.pr) == ("doing", 50, "قديمة", "")
    RoadmapItem.objects.filter(code="U-11").update(status="todo", progress=60)
    assert _sync100.sync(RoadmapItem) is False
    assert RoadmapItem.objects.get(code="U-11").status == "todo"


def test_0100_leaves_other_items_untouched():
    _item("U-09", "doing", 60, note="قديمة", pr="#1000")
    _item("U-12", "doing", 60)
    _sync100.forwards(_Apps100, None)
    other = RoadmapItem.objects.get(code="U-09")
    assert (other.status, other.progress, other.note, other.pr) == ("doing", 60, "قديمة", "#1000")
    assert RoadmapItem.objects.get(code="U-12").status == "doing"


def test_0100_empty_database_stays_empty_and_creates_no_item():
    _sync100.forwards(_Apps100, None)
    assert RoadmapItem.objects.count() == 0
    assert not RoadmapDecision.objects.exists()
    assert not RoadmapKpi.objects.exists()


def test_0100_publishes_nothing_a_public_repo_must_not_say():
    import re

    text = f"{_sync100.__doc__} {_sync100.NOTE} {' '.join(_sync100.PRS)}"
    for bad in ("C:/", "C:\\", "D:\\", "localhost", "railway.app", "@", "8011"):
        assert bad not in text
    assert not re.search(r"\d{11}|\b[0-9a-f]{40}\b", text)
    assert _sync100.Migration.dependencies == [("roadmap", "0099_sync_cln03_done_2026_11_27")]


# ── 0101: مسار التقرير الشهري وروابط أولياء الأمور (طلب المالك، 2026-11-30) ──

_sync101 = importlib.import_module("roadmap.migrations.0101_sync_monthly_report_2026_11_30")


class _Apps101:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _spec101(code):
    return next(s for s in _sync101.ITEMS if s["code"] == code)


def test_0101_creates_both_items_once_with_listed_fields():
    assert _sync101.sync(RoadmapItem) == ["N-180", "N-181"]
    n180 = RoadmapItem.objects.get(code="N-180")
    assert (n180.status, n180.progress, n180.pr) == ("done", 100, "#1553 #1554")
    assert (n180.src, n180.lane, n180.gate, n180.effort) == ("N", "product", "", 2.0)
    assert str(n180.start_date) == "2026-11-29" and str(n180.end_date) == "2026-11-29"
    assert n180.date_basis == "من تواريخ الدمج؛ سُجّل 2026-11-30"
    assert n180.title == "روابط تقارير الأداء الشهرية لأولياء الأمور وتصديرها إلى Excel"
    assert (
        n180.criterion == "لكل طالب رابط خاص يفتح تقريره مباشرة، وملف Excel بالروابط للمخوّل وحده."
    )
    assert (
        n180.note
        == "[2026-11-30] بند جديد. منشور ومستعمل على الإنتاج: رُفعت دفعة تقارير وأُرسلت روابطها."
    )
    n181 = RoadmapItem.objects.get(code="N-181")
    assert (n181.status, n181.progress, n181.pr) == ("doing", 80, "#1555 #1556 #1557 #1564")
    assert (n181.src, n181.lane, n181.gate, n181.effort) == ("N", "product", "", 2.0)
    assert str(n181.start_date) == "2026-11-29" and n181.end_date is None
    assert (
        n181.title == "التقرير الشهري لأداء الطلبة: دورة الرصد والاعتماد وتوليد PDF ولوحات الإنجاز"
    )
    assert (
        n181.criterion
        == "دورة شهرية كاملة على الإنتاج: رصد المعلمين ثم اعتماد المسؤول ثم توليد التقارير والروابط."
    )
    assert (
        n181.note
        == "[2026-11-30] بند جديد. الشيفرة مدموجة ومنشورة؛ يُغلق بعد أول دورة حقيقية على الإنتاج."
    )


def test_0101_second_run_changes_nothing_and_never_rewrites():
    _sync101.sync(RoadmapItem)
    RoadmapItem.objects.filter(code="N-181").update(status="done", progress=100)
    assert _sync101.sync(RoadmapItem) == []
    n181 = RoadmapItem.objects.get(code="N-181")
    assert (n181.status, n181.progress) == ("done", 100)
    assert RoadmapItem.objects.filter(code__in=["N-180", "N-181"]).count() == 2


def test_0101_existing_code_is_left_untouched():
    RoadmapItem.objects.create(
        code="N-180", lane="product", title="بندٌ قائم", status="doing", progress=50, pr=""
    )
    assert _sync101.sync(RoadmapItem) == ["N-181"]
    seeded = RoadmapItem.objects.get(code="N-180")
    assert (seeded.title, seeded.status, seeded.progress, seeded.pr) == (
        "بندٌ قائم",
        "doing",
        50,
        "",
    )


def test_0101_pr_already_carried_by_other_item_is_not_duplicated():
    RoadmapItem.objects.create(
        code="WNG-09", lane="product", title="بندٌ قائم", status="doing", progress=10, pr="#1564"
    )
    assert _sync101.sync(RoadmapItem) == ["N-180"]
    assert RoadmapItem.objects.filter(code="N-181").exists() is False
    assert RoadmapItem.objects.get(code="WNG-09").pr == "#1564"


def test_0101_leaves_other_items_untouched():
    RoadmapItem.objects.create(
        code="WNG-01", lane="product", title="بندٌ آخر", status="doing", progress=50, pr="#1463"
    )
    _sync101.sync(RoadmapItem)
    other = RoadmapItem.objects.get(code="WNG-01")
    assert (other.title, other.status, other.progress, other.pr) == (
        "بندٌ آخر",
        "doing",
        50,
        "#1463",
    )


def test_0101_forwards_noop_on_empty_db_and_idempotent_after():
    _sync101.forwards(_Apps101, None)
    assert RoadmapItem.objects.count() == 0
    _sync101.forwards(_Apps101, None)
    assert RoadmapItem.objects.count() == 0
    RoadmapItem.objects.create(
        code="WNG-01", lane="product", title="بندٌ", status="doing", progress=5
    )
    _sync101.forwards(_Apps101, None)
    _sync101.forwards(_Apps101, None)
    assert RoadmapItem.objects.filter(code__startswith="N-18").count() == 2


def test_0101_spec_has_no_owner_gate_and_correct_order():
    assert all(s["code"] for s in _sync101.ITEMS)
    assert [s["code"] for s in _sync101.ITEMS] == ["N-180", "N-181"]
    assert _spec101("N-180")["sort_order"] < _spec101("N-181")["sort_order"]
    assert _sync101.Migration.dependencies == [("roadmap", "0100_sync_u11_done_2026_11_28")]


def test_0101_publishes_nothing_a_public_repo_must_not_say():
    import re

    text = " ".join(
        [_sync101.__doc__]
        + [f"{s['title']} {s['criterion']} {s['note']} {s['pr']}" for s in _sync101.ITEMS]
    )
    for bad in ("C:/", "C:\\", "D:\\", "localhost", "railway.app", "@", "8011"):
        assert bad not in text
    assert not re.search(r"\d{11}|\b[0-9a-f]{40}\b", text)


# ── 0102: مسار عودة العيادة واستمارات المتابعة (طلب المالك، 2026-11-30) ──

_sync102 = importlib.import_module("roadmap.migrations.0102_sync_clinic_return_followup_2026_11_30")


class _Apps102:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _spec102(code):
    return next(s for s in _sync102.ITEMS if s["code"] == code)


def _snapshot102():
    return list(
        RoadmapItem.objects.order_by("code").values_list(
            "code", "status", "progress", "note", "pr", "title", "start_date", "end_date"
        )
    )


def _n174(**over):
    fields = {"status": "done", "progress": 100, "pr": "#1520 #1521", "note": "قديمة"}
    fields.update(over)
    return RoadmapItem.objects.create(code="N-174", lane="product", title="بندٌ", **fields)


def test_0102_creates_both_items_once_with_listed_fields():
    assert _sync102.sync(RoadmapItem) == ["N-182", "N-183"]
    n182 = RoadmapItem.objects.get(code="N-182")
    assert (n182.status, n182.progress, n182.pr) == ("done", 100, "#1546 #1547")
    assert (n182.src, n182.lane, n182.gate, n182.effort) == ("N", "product", "", 2.0)
    assert (str(n182.start_date), str(n182.end_date)) == ("2026-11-28", "2026-11-28")
    assert n182.date_basis == "من تواريخ الدمج؛ سُجّل 2026-11-30"
    assert n182.title == (
        "مسار عودة الطالب من العيادة: في الطريق من العيادة وتنبيه المشرف ثم معلم الحصة"
    )
    assert n182.criterion == (
        "العائد من العيادة يبقى في الطريق حتى يؤكد المشرف أو معلم الحصة وصوله، "
        "وينبَّه المشرف ثم المعلم بعد المهلة."
    )
    assert n182.note == "[2026-11-30] بند جديد. مدموج ومنشور؛ لم يُقَس الاستعمال الفعلي في المدرسة."
    n183 = RoadmapItem.objects.get(code="N-183")
    assert (n183.status, n183.progress, n183.pr) == ("done", 100, "#1550 #1551 #1552")
    assert (n183.src, n183.lane, n183.gate, n183.effort) == ("N", "product", "", 2.0)
    assert (str(n183.start_date), str(n183.end_date)) == ("2026-11-28", "2026-11-29")
    assert n183.title == "محرك استمارات متابعة الأداء: الاستمارات الإدارية والأكاديمية"
    assert n183.criterion == (
        "استمارات المتابعة الإدارية والأكاديمية تُملأ وتُرسل من محرك واحد "
        "وتظهر في قائمة متابعة الأداء للمخوّل وحده."
    )
    assert n183.note == n182.note


def test_0102_second_run_changes_nothing_and_never_rewrites():
    _sync102.sync(RoadmapItem)
    RoadmapItem.objects.filter(code="N-183").update(status="doing", progress=90)
    before = _snapshot102()
    assert _sync102.sync(RoadmapItem) == []
    assert _snapshot102() == before


def test_0102_existing_code_is_left_untouched():
    RoadmapItem.objects.create(
        code="N-182", lane="product", title="بندٌ قائم", status="doing", progress=50, pr=""
    )
    assert _sync102.sync(RoadmapItem) == ["N-183"]
    seeded = RoadmapItem.objects.get(code="N-182")
    assert (seeded.title, seeded.status, seeded.progress, seeded.pr) == (
        "بندٌ قائم",
        "doing",
        50,
        "",
    )


def test_0102_pr_already_carried_by_other_item_is_not_duplicated():
    RoadmapItem.objects.create(
        code="WNG-09", lane="product", title="بندٌ قائم", status="doing", progress=10, pr="#1550"
    )
    assert _sync102.sync(RoadmapItem) == ["N-182"]
    assert RoadmapItem.objects.filter(code="N-183").exists() is False
    assert RoadmapItem.objects.get(code="WNG-09").pr == "#1550"


def test_0102_spec_has_no_owner_gate_and_correct_order():
    assert [s["code"] for s in _sync102.ITEMS] == ["N-182", "N-183"]
    assert _spec102("N-182")["sort_order"] < _spec102("N-183")["sort_order"]
    assert _sync102.Migration.dependencies == [("roadmap", "0101_sync_monthly_report_2026_11_30")]


def test_0102_n174_gets_the_pr_and_note_once_when_expected():
    _n174()
    assert _sync102.update_n174(RoadmapItem) is True
    item = RoadmapItem.objects.get(code="N-174")
    assert (item.status, item.progress) == ("done", 100)
    assert item.pr == "#1520 #1521 #1549"
    assert item.note == "قديمة\n[2026-11-30] أُضيف #1549: قرائن آلية بجانب المؤشرات 1 و2 و3."


def test_0102_n174_second_run_changes_nothing_and_note_not_repeated():
    _n174()
    assert _sync102.update_n174(RoadmapItem) is True
    # التشغيلُ الأوّل يُنشئ N-182 وN-183؛ اللقطةُ بعده لقياس إعادة التشغيل فقط.
    _sync102.forwards(_Apps102, None)
    before = _snapshot102()
    assert _sync102.update_n174(RoadmapItem) is False
    _sync102.forwards(_Apps102, None)
    assert _snapshot102() == before
    assert RoadmapItem.objects.get(code="N-174").note.count("أُضيف #1549") == 1


def test_0102_n174_note_already_present_is_not_appended_again():
    _n174(note="قديمة\n[2026-11-30] أُضيف #1549: قرائن آلية بجانب المؤشرات 1 و2 و3.")
    assert _sync102.update_n174(RoadmapItem) is True
    item = RoadmapItem.objects.get(code="N-174")
    assert item.pr == "#1520 #1521 #1549"
    assert item.note.count("أُضيف #1549") == 1


def test_0102_n174_untouched_when_any_expected_field_differs():
    variants = [{"status": "doing"}, {"progress": 99}, {"pr": "#1520"}, {"pr": "#1521 #1520"}]
    for over in variants:
        RoadmapItem.objects.filter(code="N-174").delete()
        _n174(**over)
        assert _sync102.update_n174(RoadmapItem) is False
        item = RoadmapItem.objects.get(code="N-174")
        assert item.note == "قديمة"
        assert item.pr == over.get("pr", "#1520 #1521")


def test_0102_n174_absent_is_a_noop():
    assert _sync102.update_n174(RoadmapItem) is False
    assert not RoadmapItem.objects.filter(code="N-174").exists()


def test_0102_leaves_other_items_untouched():
    RoadmapItem.objects.create(
        code="WNG-01", lane="product", title="بندٌ آخر", status="doing", progress=50, pr="#1463"
    )
    _n174(note="")
    _sync102.forwards(_Apps102, None)
    other = RoadmapItem.objects.get(code="WNG-01")
    assert (other.title, other.status, other.progress, other.pr) == (
        "بندٌ آخر",
        "doing",
        50,
        "#1463",
    )


def test_0102_forwards_noop_on_empty_db_and_idempotent_after():
    _sync102.forwards(_Apps102, None)
    assert RoadmapItem.objects.count() == 0
    _sync102.forwards(_Apps102, None)
    assert RoadmapItem.objects.count() == 0
    RoadmapItem.objects.create(code="WNG-01", lane="product", title="بندٌ", status="doing")
    _sync102.forwards(_Apps102, None)
    _sync102.forwards(_Apps102, None)
    assert RoadmapItem.objects.filter(code__in=["N-182", "N-183"]).count() == 2


def test_0102_publishes_nothing_a_public_repo_must_not_say():
    import re

    text = " ".join(
        [_sync102.__doc__, _sync102.NOTE, _sync102.UPDATE_NOTE]
        + [f"{s['title']} {s['criterion']} {s['pr']}" for s in _sync102.ITEMS]
    )
    for bad in ("C:/", "C:\\", "D:\\", "localhost", "railway.app", "@", "8011"):
        assert bad not in text
    assert not re.search(r"\d{11}|\b[0-9a-f]{40}\b", text)


# ── 0103: تصحيحُ نسب تقدّم بنود العيادة وفق تدقيق 2026-11-26 ──

_sync103 = importlib.import_module("roadmap.migrations.0103_sync_clinic_progress_2026_11_30")


class _Apps103:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _cln103(code, status="doing", progress=0, **over):
    fields = {"status": status, "progress": progress, "note": "قديمة", "title": "بندٌ"}
    fields.update(over)
    return RoadmapItem.objects.create(code=code, lane="product", **fields)


def _all_expected103():
    for spec in _sync103.ITEMS:
        _cln103(spec["code"])


def _spec103(code):
    return next(s for s in _sync103.ITEMS if s["code"] == code)


def test_0103_updates_each_expected_item_and_keeps_its_status():
    _all_expected103()
    assert sorted(_sync103.sync(RoadmapItem)) == sorted(s["code"] for s in _sync103.ITEMS)
    expected = {s["code"]: s["progress"] for s in _sync103.ITEMS}
    assert expected["CLN-00"] == 75 and expected["CLN-02"] == 90
    for code, progress in expected.items():
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress) == ("doing", progress)


def test_0103_appends_the_stamped_note_with_the_remaining_text_verbatim():
    _cln103("CLN-00")
    _sync103.forwards(_Apps103, None)
    item = RoadmapItem.objects.get(code="CLN-00")
    assert item.note == (
        "قديمة\n[2026-11-30] تقدير التقدم من تدقيق 2026-11-26. "
        "الباقي: إغلاق البنود الفرعية المفتوحة وقياس زمن التسجيل."
    )


def test_0103_second_run_changes_nothing_and_note_not_repeated():
    _all_expected103()
    _sync103.forwards(_Apps103, None)
    before = list(
        RoadmapItem.objects.order_by("code").values_list("code", "status", "progress", "note")
    )
    assert _sync103.sync(RoadmapItem) == []
    _sync103.forwards(_Apps103, None)
    after = list(
        RoadmapItem.objects.order_by("code").values_list("code", "status", "progress", "note")
    )
    assert after == before
    for spec in _sync103.ITEMS:
        note = RoadmapItem.objects.get(code=spec["code"]).note
        assert note.count("تقدير التقدم من تدقيق") == 1


def test_0103_note_already_stamped_is_not_appended_again():
    stamped = "قديمة\n[2026-11-30] تقدير التقدم من تدقيق 2026-11-26. الباقي: نص قديم."
    _cln103("CLN-07", note=stamped)
    assert _sync103.update_item(RoadmapItem, _spec103("CLN-07")) is True
    item = RoadmapItem.objects.get(code="CLN-07")
    assert item.progress == 80
    assert item.note == stamped


def test_0103_item_the_developer_already_moved_is_not_touched():
    _cln103("CLN-13", progress=10)
    _cln103("CLN-14", status="todo")
    _cln103("CLN-17", status="done", progress=100, note="تمت")
    assert _sync103.sync(RoadmapItem) == []
    for code, status, progress in (
        ("CLN-13", "doing", 10),
        ("CLN-14", "todo", 0),
        ("CLN-17", "done", 100),
    ):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress) == (status, progress)
    assert RoadmapItem.objects.get(code="CLN-17").note == "تمت"


def test_0103_leaves_other_items_untouched():
    _cln103("CLN-01", progress=0)
    _cln103("CLN-03", status="todo", progress=0, title="عنوانٌ آخر", pr="#1400")
    _cln103("CLN-09")
    _sync103.forwards(_Apps103, None)
    other = RoadmapItem.objects.get(code="CLN-01")
    assert (other.status, other.progress, other.note) == ("doing", 0, "قديمة")
    untouched = RoadmapItem.objects.get(code="CLN-03")
    assert (untouched.title, untouched.status, untouched.progress, untouched.pr) == (
        "عنوانٌ آخر",
        "todo",
        0,
        "#1400",
    )
    assert RoadmapItem.objects.get(code="CLN-09").progress == 80


def test_0103_forwards_noop_on_empty_db_and_idempotent_after():
    _sync103.forwards(_Apps103, None)
    assert RoadmapItem.objects.count() == 0
    _all_expected103()
    _sync103.forwards(_Apps103, None)
    _sync103.forwards(_Apps103, None)
    assert RoadmapItem.objects.count() == len(_sync103.ITEMS)


def test_0103_depends_on_0102():
    assert _sync103.Migration.dependencies == [
        ("roadmap", "0102_sync_clinic_return_followup_2026_11_30")
    ]


# ── 0104: إغلاقُ خمسة بنود بقرار المالك المباشر (طلب المالك، 2026-11-30) ──

_sync104 = importlib.import_module("roadmap.migrations.0104_sync_owner_closures_2026_11_30")


class _Apps104:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _cln104(code, status="doing", progress=0, **over):
    fields = {"status": status, "progress": progress, "note": "قديمة", "title": "بندٌ"}
    fields.update(over)
    return RoadmapItem.objects.create(code=code, lane="product", **fields)


def _all_expected104():
    for spec in _sync104.ITEMS:
        _cln104(spec["code"], progress=spec["expected"])


def _spec104(code):
    return next(s for s in _sync104.ITEMS if s["code"] == code)


def test_0104_closes_each_expected_item_once_with_done_100_and_date():
    from datetime import date

    _all_expected104()
    assert sorted(_sync104.sync(RoadmapItem)) == sorted(s["code"] for s in _sync104.ITEMS)
    for spec in _sync104.ITEMS:
        item = RoadmapItem.objects.get(code=spec["code"])
        assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 11, 30))
        assert item.note.count("أُغلق بقرار المالك المباشر") == 1


def test_0104_appends_the_closing_note_verbatim_after_existing_text():
    _cln104("QCC-01", progress=83)
    _sync104.forwards(_Apps104, None)
    item = RoadmapItem.objects.get(code="QCC-01")
    assert item.note == (
        "قديمة\n[2026-11-30] أُغلق بقرار المالك المباشر بعد معاينة على الإنتاج "
        "(حاسوب ومحاكاة عرض 375 في المتصفح؛ لا جهاز لمس حقيقي)."
    )


def test_0104_second_run_changes_nothing_and_note_not_repeated():
    _all_expected104()
    _sync104.forwards(_Apps104, None)
    before = list(
        RoadmapItem.objects.order_by("code").values_list(
            "code", "status", "progress", "end_date", "note"
        )
    )
    assert _sync104.sync(RoadmapItem) == []
    _sync104.forwards(_Apps104, None)
    after = list(
        RoadmapItem.objects.order_by("code").values_list(
            "code", "status", "progress", "end_date", "note"
        )
    )
    assert after == before
    for spec in _sync104.ITEMS:
        note = RoadmapItem.objects.get(code=spec["code"]).note
        assert note.count("أُغلق بقرار المالك المباشر") == 1


def test_0104_note_already_marked_is_not_appended_again():
    marked = "قديمة\n[2026-11-30] أُغلق بقرار المالك المباشر بعد معاينة. نصٌّ سابق."
    _cln104("N-045", progress=83, note=marked)
    assert _sync104.close_item(RoadmapItem, _spec104("N-045")) is True
    item = RoadmapItem.objects.get(code="N-045")
    assert item.status == "done"
    assert item.note == marked


def test_0104_mismatched_progress_is_not_touched():
    _cln104("QCC-01b", progress=70, note="تقدّمٌ مختلف")
    _cln104("VI-30a", progress=84)
    assert _sync104.sync(RoadmapItem) == []
    for code, progress in (("QCC-01b", 70), ("VI-30a", 84)):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.end_date) == ("doing", progress, None)
    assert RoadmapItem.objects.get(code="QCC-01b").note == "تقدّمٌ مختلف"


def test_0104_non_doing_status_is_not_touched():
    _cln104("N-047", status="blocked", progress=80)
    _cln104("N-045", status="todo", progress=83)
    assert _sync104.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="N-047").status == "blocked"
    assert RoadmapItem.objects.get(code="N-045").status == "todo"


def test_0104_leaves_qcc09_and_n050_and_others_untouched():
    _cln104("QCC-09", progress=83)
    _cln104("N-050", progress=80)
    _cln104("QCC-02", progress=0)
    _sync104.forwards(_Apps104, None)
    for code, progress in (("QCC-09", 83), ("N-050", 80), ("QCC-02", 0)):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.end_date, item.note) == (
            "doing",
            progress,
            None,
            "قديمة",
        )


def test_0104_forwards_noop_on_empty_db_and_idempotent_after():
    _sync104.forwards(_Apps104, None)
    assert RoadmapItem.objects.count() == 0
    _all_expected104()
    _sync104.forwards(_Apps104, None)
    _sync104.forwards(_Apps104, None)
    assert RoadmapItem.objects.count() == len(_sync104.ITEMS)


def test_0104_spec_codes_and_dependency_on_0103():
    assert [s["code"] for s in _sync104.ITEMS] == [
        "QCC-01",
        "QCC-01b",
        "VI-30a",
        "N-045",
        "N-047",
    ]
    assert [s["expected"] for s in _sync104.ITEMS] == [83, 80, 83, 83, 80]
    assert _sync104.Migration.dependencies == [("roadmap", "0103_sync_clinic_progress_2026_11_30")]


# ── 0105: سدُّ فجوة المزامنة — U-11 وحقلا الطلبات في N-181 وR-5 وبندان جديدان (2026-11-30) ──

_sync105 = importlib.import_module("roadmap.migrations.0105_sync_unsynced_merged_2026_11_30")


class _Apps105:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _item105(code, status="todo", progress=0, **over):
    fields = {"status": status, "progress": progress, "note": "قديمة", "title": "بندٌ", "pr": ""}
    fields.update(over)
    return RoadmapItem.objects.create(code=code, lane="product", **fields)


def test_0105_u11_todo_zero_becomes_done_with_date_prs_and_note():
    from datetime import date

    _item105("U-11")
    assert _sync105.sync_u11(RoadmapItem) is True
    item = RoadmapItem.objects.get(code="U-11")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 11, 28))
    assert item.pr == "#1527 #1541 #1544"
    assert item.note == (
        "قديمة\n[2026-11-30] منجز ومنشور: المحو يجهّل السجل الأكاديمي ولا يحذفه، "
        "ولا ينفَّذ إلا بتوقيعين أحدهما لمسؤول حماية البيانات."
    )


def test_0105_u11_is_left_when_status_or_progress_differs():
    _item105("U-11", status="todo", progress=10, pr="#1527")
    assert _sync105.sync_u11(RoadmapItem) is False
    item = RoadmapItem.objects.get(code="U-11")
    assert (item.status, item.progress, item.pr, item.note) == ("todo", 10, "#1527", "قديمة")
    RoadmapItem.objects.filter(code="U-11").update(status="doing", progress=0)
    assert _sync105.sync_u11(RoadmapItem) is False
    assert RoadmapItem.objects.get(code="U-11").status == "doing"


def test_0105_pr_field_of_n181_changes_only_on_exact_match():
    _item105("N-181", status="doing", progress=80, pr="#1555 #1556 #1557 #1564", note="ملاحظة")
    _item105("R-5", status="done", progress=100, pr="#504 #1373")
    _sync105.forwards(_Apps105, None)
    n181 = RoadmapItem.objects.get(code="N-181")
    assert n181.pr == "#1555 #1556 #1557 #1564 #1563"
    assert (n181.status, n181.progress, n181.note) == ("doing", 80, "ملاحظة")
    assert RoadmapItem.objects.get(code="R-5").pr == "#504 #1373"


def test_0105_pr_field_of_r5_changes_on_exact_match_only_its_pr():
    _item105("R-5", status="done", progress=100, pr="#504")
    _sync105.forwards(_Apps105, None)
    item = RoadmapItem.objects.get(code="R-5")
    assert item.pr == "#504 #1489"
    assert (item.status, item.progress, item.note) == ("done", 100, "قديمة")


def test_0105_new_items_are_created_once_with_listed_fields():
    from datetime import date

    _item105("X-01", status="doing", progress=50)
    _sync105.forwards(_Apps105, None)
    _sync105.forwards(_Apps105, None)
    assert RoadmapItem.objects.filter(code="N-184").count() == 1
    assert RoadmapItem.objects.filter(code="N-185").count() == 1
    n184 = RoadmapItem.objects.get(code="N-184")
    assert (n184.src, n184.lane, n184.status, n184.progress) == ("N", "quality", "done", 100)
    assert (n184.start_date, n184.end_date) == (date(2026, 11, 19), date(2026, 11, 20))
    assert n184.date_basis == "من تواريخ الدمج؛ سُجّل 2026-11-30"
    assert (n184.effort, n184.gate, n184.pr) == (
        2.0,
        "",
        "#1462 #1467 #1468 #1471 #1472 #1473 #1474 #1476 #1483 #1490",
    )
    assert n184.note == "[2026-11-30] بند جديد لتسجيل طلبات مدموجة."
    n185 = RoadmapItem.objects.get(code="N-185")
    assert (n185.lane, n185.status, n185.progress) == ("frontend", "done", 100)
    assert (n185.start_date, n185.end_date) == (date(2026, 11, 26), date(2026, 11, 28))
    assert n185.pr == "#1524 #1542 #1548"
    assert n185.criterion == "الطلبات المذكورة مدموجة ومنشورة."


def test_0105_existing_code_is_left_untouched_and_other_new_item_still_created():
    _item105("N-184", status="doing", progress=40, title="عنوانٌ للمالك")
    _sync105.forwards(_Apps105, None)
    n184 = RoadmapItem.objects.get(code="N-184")
    assert (n184.title, n184.status, n184.progress) == ("عنوانٌ للمالك", "doing", 40)
    assert RoadmapItem.objects.filter(code="N-185").count() == 1


def test_0105_pr_already_carried_by_another_item_does_not_block_creation():
    _item105("N-155", status="done", progress=100, pr="#1462 #1483 #1490")
    _sync105.forwards(_Apps105, None)
    assert RoadmapItem.objects.filter(code="N-184").exists() is True
    assert RoadmapItem.objects.filter(code="N-185").exists() is True


def test_0105_leaves_other_items_untouched():
    _item105("X-01", status="doing", progress=50, note="ملاحظة المطوّر", pr="#999")
    _item105("N-155", status="done", progress=100, pr="#1462 #1483 #1490")
    _sync105.forwards(_Apps105, None)
    x01 = RoadmapItem.objects.get(code="X-01")
    assert (x01.status, x01.progress, x01.note, x01.pr) == ("doing", 50, "ملاحظة المطوّر", "#999")
    n155 = RoadmapItem.objects.get(code="N-155")
    assert n155.pr == "#1462 #1483 #1490"


def test_0105_forwards_noop_on_empty_db_and_idempotent_after():
    _sync105.forwards(_Apps105, None)
    assert RoadmapItem.objects.count() == 0
    _item105("U-11")
    _item105("N-181", status="doing", progress=80, pr="#1555 #1556 #1557 #1564")
    _item105("R-5", status="done", progress=100, pr="#504")
    _sync105.forwards(_Apps105, None)
    assert _sync105.sync(RoadmapItem) == []
    _sync105.forwards(_Apps105, None)
    assert RoadmapItem.objects.count() == 5
    assert RoadmapItem.objects.get(code="U-11").note.count("منجز ومنشور: المحو يجهّل") == 1


def test_0105_spec_codes_and_dependency_on_0104():
    assert [s["code"] for s in _sync105.NEW_ITEMS] == ["N-184", "N-185"]
    assert [(s["code"], s["old"], s["new"]) for s in _sync105.PR_UPDATES] == [
        ("N-181", "#1555 #1556 #1557 #1564", "#1555 #1556 #1557 #1564 #1563"),
        ("R-5", "#504", "#504 #1489"),
    ]
    assert _sync105.Migration.dependencies == [("roadmap", "0104_sync_owner_closures_2026_11_30")]


# ── 0106: إغلاقُ QCC-09 وN-050 بقرار المالك المباشر وتصحيحُ نصّيهما (2026-12-01) ──

_sync106 = importlib.import_module("roadmap.migrations.0106_sync_owner_closures_2026_12_01")


class _Apps106:
    @staticmethod
    def get_model(_app, name):
        return {"RoadmapItem": RoadmapItem}[name]


def _item106(code, status="doing", progress=90, **over):
    fields = {
        "status": status,
        "progress": progress,
        "note": "قديمة",
        "title": "مركزُ قيادة الجودة: إعادةُ تخطيط اللوحة (ستُّ مجموعاتٍ)",
        "criterion": "ستُّ مجموعاتٍ وبطاقتان متجاورتان",
        "pr": "",
    }
    fields.update(over)
    return RoadmapItem.objects.create(code=code, lane="quality", **fields)


def test_0106_closes_qcc09_once_and_corrects_its_title_and_criterion():
    from datetime import date

    _item106("QCC-09")
    assert _sync106.sync(RoadmapItem) == ["QCC-09"]
    item = RoadmapItem.objects.get(code="QCC-09")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 1))
    assert item.title == "مركزُ قيادة الجودة: إعادةُ تخطيط اللوحة (خمسُ مجموعاتٍ)"
    assert item.criterion == "خمسُ مجموعاتٍ وبطاقتان متجاورتان"
    assert item.note == (
        "قديمة\n[2026-12-01] أُغلق بقرار المالك المباشر: "
        "اعتُمدت خمس مجموعات لا ست وصُحّح العنوان والمعيار."
    )


def test_0106_closes_n050_and_corrects_only_its_criterion():
    _item106(
        "N-050",
        title="ختمُ التقرير",
        criterion="ختمٌ (الاسمُ ووقتُ الدوحة) عند وجود البيانات",
    )
    _sync106.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="N-050")
    assert (item.status, item.progress) == ("done", 100)
    assert item.title == "ختمُ التقرير"
    assert item.criterion == "ختمٌ (الاسمُ وحده) عند وجود البيانات"
    assert item.note.endswith(
        "[2026-12-01] أُغلق بقرار المالك المباشر بعد معاينته PDF على الإنتاج: "
        "التوقيع بالاسم وحده (#1352) وصُحّح المعيار."
    )


def test_0106_missing_phrase_keeps_the_text_and_still_closes():
    _item106("N-050", criterion="معيارٌ بلا العبارة")
    _sync106.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="N-050")
    assert item.status == "done"
    assert item.criterion == "معيارٌ بلا العبارة"


def test_0106_item_that_differs_from_expectation_is_left_untouched():
    _item106("QCC-09", progress=80)
    _item106("N-050", status="todo", progress=90, criterion="ختمٌ (الاسمُ ووقتُ الدوحة)")
    assert _sync106.sync(RoadmapItem) == []
    qcc = RoadmapItem.objects.get(code="QCC-09")
    assert (qcc.status, qcc.progress, qcc.note) == ("doing", 80, "قديمة")
    assert "ستُّ مجموعاتٍ" in qcc.title
    n050 = RoadmapItem.objects.get(code="N-050")
    assert (n050.status, n050.criterion, n050.note) == (
        "todo",
        "ختمٌ (الاسمُ ووقتُ الدوحة)",
        "قديمة",
    )


def test_0106_runs_once_without_repeating_note_or_replacement_and_keeps_a_third_item():
    _item106("QCC-09")
    _item106("N-050", criterion="الاسمُ ووقتُ الدوحة")
    _item106("N-045", status="doing", progress=90, note="ملاحظة", criterion="الاسمُ ووقتُ الدوحة")
    _sync106.forwards(_Apps106, None)
    _sync106.forwards(_Apps106, None)
    assert _sync106.sync(RoadmapItem) == []
    qcc = RoadmapItem.objects.get(code="QCC-09")
    assert qcc.note.count("أُغلق بقرار المالك المباشر") == 1
    assert qcc.title.count("خمسُ مجموعاتٍ") == 1
    n45 = RoadmapItem.objects.get(code="N-045")
    assert (n45.status, n45.progress, n45.note, n45.criterion) == (
        "doing",
        90,
        "ملاحظة",
        "الاسمُ ووقتُ الدوحة",
    )


def test_0106_forwards_noop_on_empty_db():
    _sync106.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0


def test_0106_spec_codes_and_dependency_on_0105():
    assert [s["code"] for s in _sync106.ITEMS] == ["QCC-09", "N-050"]
    assert _sync106.Migration.dependencies == [("roadmap", "0105_sync_unsynced_merged_2026_11_30")]


# ── 0107: مطابقةُ خمسة بنودٍ ببوّابة المالك بقراره (2026-12-02) ──

_sync107 = importlib.import_module("roadmap.migrations.0107_sync_owner_reconcile_2026_12_02")

_STAMP107 = "[2026-12-02]"


def _item107(code: str, status: str, progress: int, **over: object) -> RoadmapItem:
    fields: dict[str, object] = {
        "status": status,
        "progress": progress,
        "note": "قديمة",
        "title": "بندٌ اختباريّ",
        "criterion": "معيارٌ اختباريّ",
        "pr": "",
    }
    fields.update(over)
    return RoadmapItem.objects.create(code=code, lane="quality", **fields)


def _seed107() -> None:
    _item107("CLN-16", "todo", 0)
    _item107("REP-08", "doing", 60)
    _item107("REP-09", "doing", 15)
    _item107("REP-22", "todo", 0)
    _item107("QCC-10", "doing", 50)


def test_0107_applies_the_five_items_and_keeps_other_fields() -> None:
    from datetime import date

    _seed107()
    assert _sync107.sync(RoadmapItem) == ["CLN-16", "REP-08", "REP-09", "REP-22", "QCC-10"]
    expected = {
        "CLN-16": ("deferred", 10),
        "REP-08": ("doing", 0),
        "REP-09": ("doing", 15),
        "REP-22": ("doing", 25),
        "QCC-10": ("doing", 50),
    }
    for code, (status, progress) in expected.items():
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress) == (status, progress), code
        assert item.criterion == "معيارٌ اختباريّ"
        assert item.title == "بندٌ اختباريّ"
        assert item.end_date != date(2026, 12, 2)
    assert RoadmapItem.objects.get(code="REP-08").note.endswith(
        f"{_STAMP107} قياس: git for-each-ref refs/heads = 379 فرعًا محليًّا "
        "(324 في 11-26، والمعيار 70 ثم 40)؛ العدد يزيد، فالتقدّم 0% بقرار المالك."
    )
    assert RoadmapItem.objects.get(code="REP-09").note.endswith(
        f"{_STAMP107} قياس: git worktree list = 108 أشجار (106 في 11-26)."
    )


def test_0107_runs_once_without_repeating_notes_and_noop_on_second_run() -> None:
    _seed107()
    _sync107.forwards(_Apps106, None)
    _sync107.forwards(_Apps106, None)
    assert _sync107.sync(RoadmapItem) == []
    for item in RoadmapItem.objects.all():
        assert item.note.count(_STAMP107) == 1, item.code
    rep09 = RoadmapItem.objects.get(code="REP-09")
    assert (rep09.status, rep09.progress) == ("doing", 15)


def test_0107_item_edited_by_owner_is_left_untouched() -> None:
    _seed107()
    RoadmapItem.objects.filter(code="REP-08").update(progress=40)
    RoadmapItem.objects.filter(code="QCC-10").update(status="todo")
    changed = _sync107.sync(RoadmapItem)
    assert "REP-08" not in changed
    assert "QCC-10" not in changed
    assert "CLN-16" in changed
    rep08 = RoadmapItem.objects.get(code="REP-08")
    assert (rep08.status, rep08.progress, rep08.note) == ("doing", 40, "قديمة")
    qcc = RoadmapItem.objects.get(code="QCC-10")
    assert (qcc.status, qcc.progress, qcc.note) == ("todo", 50, "قديمة")


def test_0107_missing_item_is_skipped_without_error() -> None:
    _item107("REP-22", "todo", 0)
    assert _sync107.sync(RoadmapItem) == ["REP-22"]
    assert RoadmapItem.objects.get(code="REP-22").status == "doing"


def test_0107_forwards_noop_on_empty_db() -> None:
    _sync107.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0


def test_0107_spec_codes_and_dependency_on_0106() -> None:
    assert [s["code"] for s in _sync107.ITEMS] == ["CLN-16", "REP-08", "REP-09", "REP-22", "QCC-10"]
    assert _sync107.Migration.dependencies == [("roadmap", "0106_sync_owner_closures_2026_12_01")]


# ── 0108: إغلاقُ سبعةِ بنودِ أوامرِ إنتاجٍ بإقرار المالك، وN-076 يبقى «يجري» (2026-12-02) ──

_sync108 = importlib.import_module("roadmap.migrations.0108_sync_owner_command_closures_2026_12_02")

_STAMP108 = "[2026-12-02]"
_CLOSED108 = ["U-01", "U-37", "U-39", "DBT-15", "OWN-29", "OWN-02", "CLN-05"]


def _item108(code: str, status: str, progress: int, **over: object) -> RoadmapItem:
    fields: dict[str, object] = {
        "status": status,
        "progress": progress,
        "note": "قديمة",
        "title": "بندٌ اختباريّ",
        "criterion": "معيارٌ اختباريّ",
        "pr": "",
    }
    fields.update(over)
    return RoadmapItem.objects.create(code=code, lane="ops", **fields)


def _seed108() -> None:
    for code in _CLOSED108:
        _item108(code, "deferred" if code == "OWN-02" else "todo", 0)
    _item108("N-076", "doing", 40)


def test_0108_closes_the_seven_and_keeps_n076_doing() -> None:
    from datetime import date

    _seed108()
    assert _sync108.sync(RoadmapItem) == [*_CLOSED108, "N-076"]
    for code in _CLOSED108:
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress) == ("done", 100), code
        assert item.end_date == date(2026, 12, 2), code
        assert item.title == "بندٌ اختباريّ"
        assert item.criterion == "معيارٌ اختباريّ"
        assert item.note.count(_STAMP108) == 1, code
    n076 = RoadmapItem.objects.get(code="N-076")
    assert (n076.status, n076.progress) == ("doing", 40)
    assert n076.end_date != date(2026, 12, 2)
    assert n076.note.endswith(
        f"{_STAMP108} أقرّ المالك بتشغيل الملء على الإنتاج؛ بقي حذف العمود القديم بطلب مستقل."
    )


def test_0108_runs_once_without_repeating_notes_and_noop_on_second_run() -> None:
    _seed108()
    _sync108.forwards(_Apps106, None)
    _sync108.forwards(_Apps106, None)
    assert _sync108.sync(RoadmapItem) == []
    for item in RoadmapItem.objects.all():
        assert item.note.count(_STAMP108) == 1, item.code


def test_0108_item_whose_status_differs_from_expected_is_left_untouched() -> None:
    _seed108()
    RoadmapItem.objects.filter(code="U-01").update(status="doing", progress=30)
    RoadmapItem.objects.filter(code="N-076").update(status="todo")
    changed = _sync108.sync(RoadmapItem)
    assert "U-01" not in changed
    assert "N-076" not in changed
    u01 = RoadmapItem.objects.get(code="U-01")
    assert (u01.status, u01.progress, u01.note) == ("doing", 30, "قديمة")
    n076 = RoadmapItem.objects.get(code="N-076")
    assert (n076.status, n076.progress, n076.note) == ("todo", 40, "قديمة")


def test_0108_missing_item_is_skipped_without_error() -> None:
    _item108("CLN-05", "todo", 0)
    assert _sync108.sync(RoadmapItem) == ["CLN-05"]
    assert RoadmapItem.objects.get(code="CLN-05").status == "done"


def test_0108_forwards_noop_on_empty_db() -> None:
    _sync108.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0


def test_0108_spec_codes_and_dependency_on_0107() -> None:
    assert [s["code"] for s in _sync108.ITEMS] == [*_CLOSED108, "N-076"]
    assert _sync108.Migration.dependencies == [("roadmap", "0107_sync_owner_reconcile_2026_12_02")]


# ── 0109: إغلاقُ N-076 بعد إصداريه #1584 و#1585 (2026-12-02) ──

_sync109 = importlib.import_module("roadmap.migrations.0109_sync_n076_closed_2026_12_02")


def _item109(status: str = "doing", progress: int = 40, **over: object) -> RoadmapItem:
    fields: dict[str, object] = {
        "status": status,
        "progress": progress,
        "note": "قديمة",
        "title": "بندٌ اختباريّ",
        "criterion": "معيارٌ اختباريّ",
        "pr": "",
    }
    fields.update(over)
    return RoadmapItem.objects.create(code="N-076", lane="ops", **fields)


def test_0109_closes_n076_with_both_prs_and_one_note() -> None:
    from datetime import date

    _item109()
    assert _sync109.sync(RoadmapItem) == ["N-076"]
    item = RoadmapItem.objects.get(code="N-076")
    assert (item.status, item.progress) == ("done", 100)
    assert item.end_date == date(2026, 12, 2)
    assert item.pr == "#1584 #1585"
    assert item.title == "بندٌ اختباريّ"
    assert item.criterion == "معيارٌ اختباريّ"
    assert item.note.count(_sync109.NOTE) == 1
    assert item.note.startswith("قديمة\n[2026-12-02] ")


def test_0109_runs_once_and_noop_on_second_run() -> None:
    _item109()
    _sync109.forwards(_Apps106, None)
    _sync109.forwards(_Apps106, None)
    assert _sync109.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="N-076")
    assert item.note.count(_sync109.NOTE) == 1
    assert item.pr == "#1584 #1585"


def test_0109_keeps_an_earlier_pr_and_adds_both_after_it() -> None:
    _item109(pr="#1500")
    _sync109.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="N-076").pr == "#1500 #1584 #1585"


def test_0109_does_not_repeat_a_pr_already_listed() -> None:
    _item109(pr="#1584")
    _sync109.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="N-076").pr == "#1584 #1585"


def test_0109_leaves_pr_as_is_when_the_result_would_exceed_64() -> None:
    long_pr = "#1001 #1002 #1003 #1004 #1005 #1006 #1007 #1008 #1009 #1010"
    assert len(f"{long_pr} #1584 #1585") > 64
    _item109(pr=long_pr)
    _sync109.sync(RoadmapItem)
    assert RoadmapItem.objects.get(code="N-076").pr == long_pr


def test_0109_item_whose_status_differs_from_doing_is_left_untouched() -> None:
    _item109(status="todo", progress=0)
    assert _sync109.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="N-076")
    assert (item.status, item.progress, item.note, item.pr) == ("todo", 0, "قديمة", "")


def test_0109_missing_item_and_empty_db_are_noops() -> None:
    _sync109.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync109.sync(RoadmapItem) == []


def test_0109_spec_codes_and_dependency_on_0108() -> None:
    assert _sync109.CODE == "N-076"
    assert _sync109.PRS == ("#1584", "#1585")
    assert _sync109.Migration.dependencies == [
        ("roadmap", "0108_sync_owner_command_closures_2026_12_02")
    ]


# ── 0110: تسجيلُ نتيجة تقرير تصنيف التشفير في ملاحظة CLN-05 (2026-12-02) ──

_sync110 = importlib.import_module("roadmap.migrations.0110_sync_cln05_report_note_2026_12_02")

_RESULT110 = (
    "[2026-12-02] نتيجة تقرير تصنيف التشفير على الإنتاج: لا قيمة غير مشفّرة ولا مشفّرة مرّتين "
    "ولا مجهولة في حقول السجل الصحي وزيارات العيادة؛ لا حاجة إلى ترحيل."
)


def _item110(status: str = "done", progress: int = 100, **over: object) -> RoadmapItem:
    from datetime import date

    fields: dict[str, object] = {
        "status": status,
        "progress": progress,
        "end_date": date(2026, 12, 1),
        "gate": "owner",
        "note": "قديمة",
        "title": "بندٌ اختباريّ",
        "criterion": "معيارٌ اختباريّ",
        "pr": "#1590",
    }
    fields.update(over)
    return RoadmapItem.objects.create(code="CLN-05", lane="ops", **fields)


def test_0110_appends_the_result_line_once_to_done_item() -> None:
    from datetime import date

    _item110()
    assert _sync110.sync(RoadmapItem) == ["CLN-05"]
    item = RoadmapItem.objects.get(code="CLN-05")
    assert item.note == f"قديمة\n{_RESULT110}"
    assert item.note.count(_RESULT110) == 1
    assert (item.status, item.progress) == ("done", 100)
    assert item.end_date == date(2026, 12, 1)
    assert (item.gate, item.pr) == ("owner", "#1590")
    assert item.title == "بندٌ اختباريّ"
    assert item.criterion == "معيارٌ اختباريّ"


def test_0110_runs_once_and_noop_on_second_run() -> None:
    _item110()
    _sync110.forwards(_Apps106, None)
    _sync110.forwards(_Apps106, None)
    assert _sync110.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="CLN-05")
    assert item.note.count(_RESULT110) == 1
    assert item.note.count(_sync110.NOTE_LINE) == 1


def test_0110_item_whose_status_is_not_done_is_left_untouched() -> None:
    for status in ("todo", "doing", "deferred"):
        RoadmapItem.objects.filter(code="CLN-05").delete()
        _item110(status=status, progress=0)
        assert _sync110.sync(RoadmapItem) == [], status
        item = RoadmapItem.objects.get(code="CLN-05")
        assert (item.status, item.progress, item.note) == (status, 0, "قديمة"), status


def test_0110_other_items_are_not_touched() -> None:
    _item110()
    RoadmapItem.objects.create(
        code="N-076", lane="ops", status="done", progress=100, note="قديمة", title="بندٌ آخر"
    )
    _sync110.forwards(_Apps106, None)
    other = RoadmapItem.objects.get(code="N-076")
    assert (other.status, other.progress, other.note) == ("done", 100, "قديمة")


def test_0110_missing_item_and_empty_db_are_noops() -> None:
    _sync110.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync110.sync(RoadmapItem) == []


def test_0110_spec_codes_and_dependency_on_0109() -> None:
    assert _sync110.CODE == "CLN-05"
    assert _sync110.EXPECTED_STATUS == "done"
    assert _sync110.NOTE_LINE == _RESULT110
    assert _sync110.Migration.dependencies == [("roadmap", "0109_sync_n076_closed_2026_12_02")]


# ── 0111: ملاحظاتُ N-183 وN-176 وWNG-01 وأرقامُ طلباتها (2026-12-03) ──

_sync111 = importlib.import_module("roadmap.migrations.0111_sync_wings_deputies_notes_2026_12_03")


def _item111(code: str, status: str = "done", progress: int = 100, **over: object) -> RoadmapItem:
    from datetime import date

    fields: dict[str, object] = {
        "status": status,
        "progress": progress,
        "start_date": date(2026, 11, 20),
        "end_date": date(2026, 12, 2),
        "gate": "owner",
        "note": "قديمة",
        "title": "بندٌ اختباريّ",
        "criterion": "معيارٌ اختباريّ",
        "pr": "#1580",
    }
    fields.update(over)
    return RoadmapItem.objects.create(code=code, lane="ops", **fields)


def _line111(code: str) -> str:
    return next(f"{_sync111.STAMP} {text}" for c, _prs, text in _sync111.ITEMS if c == code)


def test_0111_appends_each_note_once_and_adds_missing_pr_tokens() -> None:
    from datetime import date

    _item111("N-176", pr="#1590")
    assert _sync111.sync(RoadmapItem) == ["N-176"]
    item = RoadmapItem.objects.get(code="N-176")
    assert item.note == f"قديمة\n{_line111('N-176')}"
    assert item.note.count(_line111("N-176")) == 1
    assert item.pr == "#1590 #1591"
    assert (item.status, item.progress) == ("done", 100)
    assert (item.start_date, item.end_date) == (date(2026, 11, 20), date(2026, 12, 2))
    assert (item.gate, item.title, item.criterion) == ("owner", "بندٌ اختباريّ", "معيارٌ اختباريّ")


def test_0111_runs_once_and_noop_on_second_run() -> None:
    _item111("N-183", pr="#1590")
    _item111("WNG-01", pr="#1580 #1589 #1592")
    _sync111.forwards(_Apps106, None)
    _sync111.forwards(_Apps106, None)
    assert _sync111.sync(RoadmapItem) == []
    for code, prs in (("N-183", "#1590"), ("WNG-01", "#1580 #1589 #1592")):
        item = RoadmapItem.objects.get(code=code)
        assert item.note.count(_line111(code)) == 1, code
        assert item.pr == prs, code


def test_0111_wng01_gets_all_three_pr_tokens_once() -> None:
    _item111("WNG-01", pr="#1580")
    assert _sync111.sync(RoadmapItem) == ["WNG-01"]
    item = RoadmapItem.objects.get(code="WNG-01")
    assert item.pr == "#1580 #1589 #1592"
    assert item.note.count(_line111("WNG-01")) == 1
    assert "#1580" in _line111("WNG-01") and "2bec16e" in _line111("WNG-01")


def test_0111_item_not_done_or_below_100_is_left_untouched() -> None:
    cases = (("todo", 0), ("doing", 90), ("done", 95), ("deferred", 100))
    for status, progress in cases:
        RoadmapItem.objects.all().delete()
        _item111("N-183", status=status, progress=progress, pr="#1580")
        assert _sync111.sync(RoadmapItem) == [], (status, progress)
        item = RoadmapItem.objects.get(code="N-183")
        assert (item.status, item.progress, item.note, item.pr) == (
            status,
            progress,
            "قديمة",
            "#1580",
        ), (status, progress)


def test_0111_leaves_status_progress_dates_and_gate_as_they_are() -> None:
    from datetime import date

    _item111("N-176", pr="#1590")
    _sync111.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="N-176")
    assert (item.status, item.progress) == ("done", 100)
    assert (item.start_date, item.end_date, item.gate) == (
        date(2026, 11, 20),
        date(2026, 12, 2),
        "owner",
    )


def test_0111_other_items_are_not_touched() -> None:
    _item111("N-183", pr="#1590")
    _item111("CLN-05", pr="#1590")
    _sync111.forwards(_Apps106, None)
    other = RoadmapItem.objects.get(code="CLN-05")
    assert (other.status, other.progress, other.note, other.pr) == (
        "done",
        100,
        "قديمة",
        "#1590",
    )


def test_0111_missing_items_and_empty_db_are_noops() -> None:
    _sync111.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync111.sync(RoadmapItem) == []


def test_0111_spec_codes_and_dependency_on_0110() -> None:
    assert [code for code, _prs, _text in _sync111.ITEMS] == ["N-183", "N-176", "WNG-01"]
    assert _sync111.EXPECTED_STATUS == "done"
    assert _sync111.EXPECTED_PROGRESS == 100
    assert _sync111.Migration.dependencies == [
        ("roadmap", "0110_sync_cln05_report_note_2026_12_02")
    ]


# ── 0112: ملاحظاتُ REP-14 وREP-15 وREP-16 وREP-22 وREP-08 وأرقامُ طلباتها (2026-12-04) ──

_sync112 = importlib.import_module("roadmap.migrations.0112_sync_rep_items_2026_12_04")


def _item112(code: str, status: str = "doing", progress: int = 25, **over: object) -> RoadmapItem:
    from datetime import date

    fields: dict[str, object] = {
        "status": status,
        "progress": progress,
        "start_date": date(2026, 11, 20),
        "end_date": date(2026, 12, 2),
        "gate": "owner",
        "note": "قديمة",
        "title": "بندٌ اختباريّ",
        "criterion": "معيارٌ اختباريّ",
        "pr": "#1580",
    }
    fields.update(over)
    return RoadmapItem.objects.create(code=code, lane="ops", **fields)


def _line112(code: str) -> str:
    return next(f"{_sync112.STAMP} {text}" for c, _prs, text in _sync112.ITEMS if c == code)


def test_0112_appends_note_once_and_adds_only_the_missing_pr_tokens() -> None:
    _item112("REP-22", pr="#1580")
    _item112("REP-15", pr="")
    assert _sync112.sync(RoadmapItem) == ["REP-15", "REP-22"]
    rep22 = RoadmapItem.objects.get(code="REP-22")
    assert rep22.note == f"قديمة\n{_line112('REP-22')}"
    assert rep22.pr == "#1580 #1594"
    rep15 = RoadmapItem.objects.get(code="REP-15")
    assert rep15.pr == "#1595"
    assert rep15.note == f"قديمة\n{_line112('REP-15')}"


def test_0112_runs_once_and_noop_on_second_run() -> None:
    _item112("REP-16", pr="#1596")
    _item112("REP-14", pr="")
    _sync112.forwards(_Apps106, None)
    _sync112.forwards(_Apps106, None)
    assert _sync112.sync(RoadmapItem) == []
    for code in ("REP-16", "REP-14"):
        item = RoadmapItem.objects.get(code=code)
        assert item.note.count(_line112(code)) == 1, code
    item16 = RoadmapItem.objects.get(code="REP-16")
    assert item16.pr == "#1596"


def test_0112_done_item_is_left_untouched() -> None:
    _item112("REP-22", status="done", progress=100, pr="#1580")
    _item112("REP-08", status="done", progress=100, pr="")
    assert _sync112.sync(RoadmapItem) == []
    for code, pr in (("REP-22", "#1580"), ("REP-08", "")):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.note, item.pr) == (
            "done",
            100,
            "قديمة",
            pr,
        ), code


def test_0112_item_not_done_is_modified_even_at_zero_progress() -> None:
    _item112("REP-08", status="todo", progress=0, pr="")
    assert _sync112.sync(RoadmapItem) == ["REP-08"]
    item = RoadmapItem.objects.get(code="REP-08")
    assert (item.status, item.progress) == ("todo", 0)
    assert item.note == f"قديمة\n{_line112('REP-08')}"


def test_0112_rep14_and_rep08_keep_their_pr_as_it_is() -> None:
    _item112("REP-14", pr="#1580")
    _item112("REP-08", pr="")
    _sync112.forwards(_Apps106, None)
    rep14 = RoadmapItem.objects.get(code="REP-14")
    assert rep14.pr == "#1580"
    assert rep14.note == f"قديمة\n{_line112('REP-14')}"
    rep08 = RoadmapItem.objects.get(code="REP-08")
    assert rep08.pr == ""
    assert rep08.note == f"قديمة\n{_line112('REP-08')}"


def test_0112_leaves_status_progress_dates_gate_and_title_as_they_are() -> None:
    from datetime import date

    _item112("REP-16", status="doing", progress=90, pr="#1580")
    _sync112.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-16")
    assert (item.status, item.progress) == ("doing", 90)
    assert (item.start_date, item.end_date, item.gate) == (
        date(2026, 11, 20),
        date(2026, 12, 2),
        "owner",
    )
    assert (item.title, item.criterion) == ("بندٌ اختباريّ", "معيارٌ اختباريّ")


def test_0112_other_items_are_not_touched() -> None:
    _item112("REP-22", pr="#1580")
    _item112("CLN-05", pr="#1580")
    _sync112.forwards(_Apps106, None)
    other = RoadmapItem.objects.get(code="CLN-05")
    assert (other.status, other.progress, other.note, other.pr) == (
        "doing",
        25,
        "قديمة",
        "#1580",
    )


def test_0112_missing_items_and_empty_db_are_noops() -> None:
    _sync112.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync112.sync(RoadmapItem) == []


def test_0112_spec_codes_pr_tokens_and_dependency_on_0111() -> None:
    assert [code for code, _prs, _text in _sync112.ITEMS] == [
        "REP-14",
        "REP-15",
        "REP-16",
        "REP-22",
        "REP-08",
    ]
    prs = {code: prs for code, prs, _text in _sync112.ITEMS}
    assert prs == {
        "REP-14": "",
        "REP-15": "#1595",
        "REP-16": "#1596",
        "REP-22": "#1594",
        "REP-08": "",
    }
    assert _sync112.Migration.dependencies == [
        ("roadmap", "0111_sync_wings_deputies_notes_2026_12_03")
    ]


# ── 0113: ملاحظةُ REP-08 بعد الدفعة الثانية من حذف الفروع المحلية (2026-12-05) ──

_sync113 = importlib.import_module("roadmap.migrations.0113_sync_rep08_branches_2026_12_05")


def _line113() -> str:
    return next(f"{_sync113.STAMP} {text}" for c, text in _sync113.ITEMS if c == "REP-08")


def test_0113_appends_note_once_and_leaves_pr_as_it_is() -> None:
    _item112("REP-08", pr="")
    assert _sync113.sync(RoadmapItem) == ["REP-08"]
    item = RoadmapItem.objects.get(code="REP-08")
    assert item.note == f"قديمة\n{_line113()}"
    assert item.pr == ""


def test_0113_runs_once_and_noop_on_second_run() -> None:
    _item112("REP-08", pr="")
    _sync113.forwards(_Apps106, None)
    _sync113.forwards(_Apps106, None)
    assert _sync113.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-08")
    assert item.note.count(_line113()) == 1


def test_0113_done_item_is_left_untouched() -> None:
    _item112("REP-08", status="done", progress=100, pr="")
    assert _sync113.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-08")
    assert (item.status, item.progress, item.note, item.pr) == (
        "done",
        100,
        "قديمة",
        "",
    )


def test_0113_item_not_done_is_modified_even_at_zero_progress() -> None:
    _item112("REP-08", status="todo", progress=0, pr="")
    assert _sync113.sync(RoadmapItem) == ["REP-08"]
    item = RoadmapItem.objects.get(code="REP-08")
    assert (item.status, item.progress) == ("todo", 0)
    assert item.note == f"قديمة\n{_line113()}"


def test_0113_leaves_status_progress_dates_gate_title_and_criterion_as_they_are() -> None:
    from datetime import date

    _item112("REP-08", status="doing", progress=90, pr="#1580")
    _sync113.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-08")
    assert (item.status, item.progress) == ("doing", 90)
    assert (item.start_date, item.end_date, item.gate) == (
        date(2026, 11, 20),
        date(2026, 12, 2),
        "owner",
    )
    assert (item.title, item.criterion) == ("بندٌ اختباريّ", "معيارٌ اختباريّ")
    assert item.pr == "#1580"


def test_0113_other_items_are_not_touched() -> None:
    _item112("REP-08", pr="")
    _item112("REP-22", pr="#1580")
    _sync113.forwards(_Apps106, None)
    other = RoadmapItem.objects.get(code="REP-22")
    assert (other.status, other.progress, other.note, other.pr) == (
        "doing",
        25,
        "قديمة",
        "#1580",
    )


def test_0113_missing_item_and_empty_db_are_noops() -> None:
    _sync113.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync113.sync(RoadmapItem) == []
    _item112("REP-22", pr="#1580")
    assert _sync113.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-22").note == "قديمة"


def test_0113_spec_code_text_and_dependency_on_0112() -> None:
    assert [code for code, _text in _sync113.ITEMS] == ["REP-08"]
    text = _sync113.ITEMS[0][1]
    assert text.startswith("حُذفت دفعة ثانية من 88 فرعًا محليًّا")
    assert "git for-each-ref refs/heads = 257 فرعًا محليًّا" in text
    assert "لا تغيّر في الحالة أو التقدّم." in text
    assert _sync113.Migration.dependencies == [("roadmap", "0112_sync_rep_items_2026_12_04")]


# ── 0114: ملاحظتا REP-09 وREP-08 بعد إزالة الأشجار الراكدة والدفعة الثالثة (2026-12-05) ──

_sync114 = importlib.import_module("roadmap.migrations.0114_sync_rep09_rep08_2026_12_05")


def _line114(code: str) -> str:
    return next(f"{_sync114.STAMP} {text}" for c, text in _sync114.ITEMS if c == code)


def test_0114_appends_one_note_to_each_item_and_leaves_pr_as_it_is() -> None:
    _item112("REP-09", pr="")
    _item112("REP-08", pr="#1580")
    assert _sync114.sync(RoadmapItem) == ["REP-09", "REP-08"]
    rep09 = RoadmapItem.objects.get(code="REP-09")
    assert rep09.note == f"قديمة\n{_line114('REP-09')}"
    assert rep09.pr == ""
    rep08 = RoadmapItem.objects.get(code="REP-08")
    assert rep08.note == f"قديمة\n{_line114('REP-08')}"
    assert rep08.pr == "#1580"


def test_0114_runs_once_and_noop_on_second_run() -> None:
    _item112("REP-09", pr="")
    _item112("REP-08", pr="")
    _sync114.forwards(_Apps106, None)
    _sync114.forwards(_Apps106, None)
    assert _sync114.sync(RoadmapItem) == []
    for code in ("REP-09", "REP-08"):
        item = RoadmapItem.objects.get(code=code)
        assert item.note.count(_line114(code)) == 1, code


def test_0114_keeps_the_0113_line_already_in_rep08() -> None:
    _item112("REP-08", pr="", note=f"قديمة\n{_line113()}")
    _sync114.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-08")
    assert item.note == f"قديمة\n{_line113()}\n{_line114('REP-08')}"
    assert item.note.count(_line113()) == 1


def test_0114_done_item_is_left_untouched() -> None:
    _item112("REP-09", status="done", progress=100, pr="")
    _item112("REP-08", status="done", progress=100, pr="#1580")
    assert _sync114.sync(RoadmapItem) == []
    for code, pr in (("REP-09", ""), ("REP-08", "#1580")):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.note, item.pr) == (
            "done",
            100,
            "قديمة",
            pr,
        ), code


def test_0114_item_not_done_is_modified_even_at_zero_progress() -> None:
    _item112("REP-09", status="todo", progress=0, pr="")
    assert _sync114.sync(RoadmapItem) == ["REP-09"]
    item = RoadmapItem.objects.get(code="REP-09")
    assert (item.status, item.progress) == ("todo", 0)
    assert item.note == f"قديمة\n{_line114('REP-09')}"


def test_0114_leaves_status_progress_dates_gate_title_and_criterion_as_they_are() -> None:
    from datetime import date

    _item112("REP-09", status="doing", progress=90, pr="#1580")
    _sync114.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-09")
    assert (item.status, item.progress) == ("doing", 90)
    assert (item.start_date, item.end_date, item.gate) == (
        date(2026, 11, 20),
        date(2026, 12, 2),
        "owner",
    )
    assert (item.title, item.criterion) == ("بندٌ اختباريّ", "معيارٌ اختباريّ")
    assert item.pr == "#1580"


def test_0114_other_items_are_not_touched() -> None:
    _item112("REP-09", pr="")
    _item112("REP-22", pr="#1580")
    _sync114.forwards(_Apps106, None)
    other = RoadmapItem.objects.get(code="REP-22")
    assert (other.status, other.progress, other.note, other.pr) == (
        "doing",
        25,
        "قديمة",
        "#1580",
    )


def test_0114_missing_items_and_empty_db_are_noops() -> None:
    _sync114.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync114.sync(RoadmapItem) == []
    _item112("REP-22", pr="#1580")
    assert _sync114.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-22").note == "قديمة"


def test_0114_spec_codes_text_and_dependency_on_0113() -> None:
    assert [code for code, _text in _sync114.ITEMS] == ["REP-09", "REP-08"]
    texts = dict(_sync114.ITEMS)
    assert texts["REP-09"].startswith("أُزيلت 65 شجرة عمل راكدة")
    assert "git worktree list = 44 شجرة (108 في 12-02)" in texts["REP-09"]
    assert texts["REP-08"].startswith("حُذفت دفعة ثالثة من 65 فرعًا محليًّا")
    assert "git for-each-ref refs/heads = 194 فرعًا محليًّا" in texts["REP-08"]
    for text in texts.values():
        assert text.endswith("لا تغيّر في الحالة أو التقدّم.")
    assert _sync114.Migration.dependencies == [("roadmap", "0113_sync_rep08_branches_2026_12_05")]


# ── 0115: ملاحظتا REP-09 وREP-08 بعد إزالة أشجار المسوّدات والدفعة الرابعة (2026-12-05) ──

_sync115 = importlib.import_module("roadmap.migrations.0115_sync_rep09_rep08_batch4_2026_12_05")


def _line115(code: str) -> str:
    return next(f"{_sync115.STAMP} {text}" for c, text in _sync115.ITEMS if c == code)


def test_0115_appends_one_note_to_each_item_and_leaves_pr_as_it_is() -> None:
    _item112("REP-09", pr="")
    _item112("REP-08", pr="#1580")
    assert _sync115.sync(RoadmapItem) == ["REP-09", "REP-08"]
    rep09 = RoadmapItem.objects.get(code="REP-09")
    assert rep09.note == f"قديمة\n{_line115('REP-09')}"
    assert rep09.pr == ""
    rep08 = RoadmapItem.objects.get(code="REP-08")
    assert rep08.note == f"قديمة\n{_line115('REP-08')}"
    assert rep08.pr == "#1580"


def test_0115_runs_once_and_noop_on_second_run() -> None:
    _item112("REP-09", pr="")
    _item112("REP-08", pr="")
    _sync115.forwards(_Apps106, None)
    _sync115.forwards(_Apps106, None)
    assert _sync115.sync(RoadmapItem) == []
    for code in ("REP-09", "REP-08"):
        item = RoadmapItem.objects.get(code=code)
        assert item.note.count(_line115(code)) == 1, code


def test_0115_keeps_the_0113_and_0114_lines_already_in_the_items() -> None:
    _item112(
        "REP-09",
        pr="",
        note=f"قديمة\n{_line114('REP-09')}",
    )
    _item112(
        "REP-08",
        pr="",
        note=f"قديمة\n{_line113()}\n{_line114('REP-08')}",
    )
    _sync115.forwards(_Apps106, None)
    rep09 = RoadmapItem.objects.get(code="REP-09")
    assert rep09.note == f"قديمة\n{_line114('REP-09')}\n{_line115('REP-09')}"
    rep08 = RoadmapItem.objects.get(code="REP-08")
    assert rep08.note == f"قديمة\n{_line113()}\n{_line114('REP-08')}\n{_line115('REP-08')}"
    assert rep08.note.count(_line113()) == 1
    assert rep09.note.count(_line114("REP-09")) == 1


def test_0115_done_item_is_left_untouched() -> None:
    _item112("REP-09", status="done", progress=100, pr="")
    _item112("REP-08", status="done", progress=100, pr="#1580")
    assert _sync115.sync(RoadmapItem) == []
    for code, pr in (("REP-09", ""), ("REP-08", "#1580")):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.note, item.pr) == (
            "done",
            100,
            "قديمة",
            pr,
        ), code


def test_0115_item_not_done_is_modified_even_at_zero_progress() -> None:
    _item112("REP-09", status="todo", progress=0, pr="")
    assert _sync115.sync(RoadmapItem) == ["REP-09"]
    item = RoadmapItem.objects.get(code="REP-09")
    assert (item.status, item.progress) == ("todo", 0)
    assert item.note == f"قديمة\n{_line115('REP-09')}"


def test_0115_leaves_status_progress_dates_gate_title_and_criterion_as_they_are() -> None:
    from datetime import date

    _item112("REP-09", status="doing", progress=90, pr="#1580")
    _sync115.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-09")
    assert (item.status, item.progress) == ("doing", 90)
    assert (item.start_date, item.end_date, item.gate) == (
        date(2026, 11, 20),
        date(2026, 12, 2),
        "owner",
    )
    assert (item.title, item.criterion) == ("بندٌ اختباريّ", "معيارٌ اختباريّ")
    assert item.pr == "#1580"


def test_0115_other_items_are_not_touched() -> None:
    _item112("REP-09", pr="")
    _item112("REP-22", pr="#1580")
    _sync115.forwards(_Apps106, None)
    other = RoadmapItem.objects.get(code="REP-22")
    assert (other.status, other.progress, other.note, other.pr) == (
        "doing",
        25,
        "قديمة",
        "#1580",
    )


def test_0115_missing_items_and_empty_db_are_noops() -> None:
    _sync115.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync115.sync(RoadmapItem) == []
    _item112("REP-22", pr="#1580")
    assert _sync115.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-22").note == "قديمة"


def test_0115_spec_codes_text_and_dependency_on_0114() -> None:
    assert [code for code, _text in _sync115.ITEMS] == ["REP-09", "REP-08"]
    texts = dict(_sync115.ITEMS)
    assert texts["REP-09"].startswith("أُزيلت 11 شجرة عمل أخرى بيد المالك")
    assert "git worktree list = 32 شجرة (43 قبل الإزالة)" in texts["REP-09"]
    assert texts["REP-08"].startswith("حُذفت دفعة رابعة من 12 فرعًا محليًّا")
    assert "git for-each-ref refs/heads = 181 فرعًا محليًّا" in texts["REP-08"]
    for text in texts.values():
        assert text.endswith("لا تغيّر في الحالة أو التقدّم.")
    assert _sync115.Migration.dependencies == [("roadmap", "0114_sync_rep09_rep08_2026_12_05")]


# ── 0116: ملاحظة REP-08 بعد الدفعة الخامسة من حذف الفروع (2026-12-05) ──

_sync116 = importlib.import_module("roadmap.migrations.0116_sync_rep08_batch5_2026_12_05")


def _line116() -> str:
    return next(f"{_sync116.STAMP} {text}" for c, text in _sync116.ITEMS if c == "REP-08")


def test_0116_appends_one_note_to_rep08_and_leaves_pr_as_it_is() -> None:
    _item112("REP-08", pr="#1580")
    assert _sync116.sync(RoadmapItem) == ["REP-08"]
    item = RoadmapItem.objects.get(code="REP-08")
    assert item.note == f"قديمة\n{_line116()}"
    assert item.pr == "#1580"


def test_0116_runs_once_and_noop_on_second_run() -> None:
    _item112("REP-08", pr="")
    _sync116.forwards(_Apps106, None)
    _sync116.forwards(_Apps106, None)
    assert _sync116.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-08")
    assert item.note.count(_line116()) == 1


def test_0116_keeps_the_0113_0114_and_0115_lines_already_in_rep08() -> None:
    _item112(
        "REP-08",
        pr="",
        note=f"قديمة\n{_line113()}\n{_line114('REP-08')}\n{_line115('REP-08')}",
    )
    _sync116.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-08")
    assert item.note == (
        f"قديمة\n{_line113()}\n{_line114('REP-08')}\n{_line115('REP-08')}\n{_line116()}"
    )
    assert item.note.count(_line113()) == 1
    assert item.note.count(_line114("REP-08")) == 1
    assert item.note.count(_line115("REP-08")) == 1


def test_0116_done_item_is_left_untouched() -> None:
    _item112("REP-08", status="done", progress=100, pr="#1580")
    assert _sync116.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-08")
    assert (item.status, item.progress, item.note, item.pr) == (
        "done",
        100,
        "قديمة",
        "#1580",
    )


def test_0116_item_not_done_is_modified_even_at_zero_progress() -> None:
    _item112("REP-08", status="todo", progress=0, pr="")
    assert _sync116.sync(RoadmapItem) == ["REP-08"]
    item = RoadmapItem.objects.get(code="REP-08")
    assert (item.status, item.progress) == ("todo", 0)
    assert item.note == f"قديمة\n{_line116()}"


def test_0116_leaves_status_progress_dates_gate_title_and_criterion_as_they_are() -> None:
    from datetime import date

    _item112("REP-08", status="doing", progress=90, pr="#1580")
    _sync116.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-08")
    assert (item.status, item.progress) == ("doing", 90)
    assert (item.start_date, item.end_date, item.gate) == (
        date(2026, 11, 20),
        date(2026, 12, 2),
        "owner",
    )
    assert (item.title, item.criterion) == ("بندٌ اختباريّ", "معيارٌ اختباريّ")
    assert item.pr == "#1580"


def test_0116_does_not_touch_rep09_nor_other_items() -> None:
    _item112("REP-09", pr="")
    _item112("REP-22", pr="#1580")
    _sync116.forwards(_Apps106, None)
    for code in ("REP-09", "REP-22"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.note, item.pr) == (
            "doing",
            25,
            "قديمة",
            "#1580" if code == "REP-22" else "",
        ), code


def test_0116_missing_item_and_empty_db_are_noops() -> None:
    _sync116.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync116.sync(RoadmapItem) == []
    _item112("REP-22", pr="#1580")
    assert _sync116.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-22").note == "قديمة"


def test_0116_spec_codes_text_and_dependency_on_0115() -> None:
    assert [code for code, _text in _sync116.ITEMS] == ["REP-08"]
    text = _sync116.ITEMS[0][1]
    assert text.startswith("حُذفت دفعة خامسة من 148 فرعًا محليًّا")
    assert "git for-each-ref refs/heads = 34 فرعًا محليًّا (182 قبل الدفعة)" in text
    assert "لا تغيّر في الحالة أو التقدّم." in text
    assert text.endswith("لا تغيّر في الحالة أو التقدّم.")
    assert _sync116.Migration.dependencies == [
        ("roadmap", "0115_sync_rep09_rep08_batch4_2026_12_05")
    ]


# ── 0117: إغلاق OWN-08 بقرار المالك (2026-12-05) ──

_sync117 = importlib.import_module("roadmap.migrations.0117_close_own08_2026_12_05")


def _line117() -> str:
    return f"{_sync117.STAMP} {_sync117.TEXT}"


def test_0117_closes_own08_todo_once_with_end_date_and_note() -> None:
    from datetime import date

    _item112("OWN-08", status="todo", progress=0, end_date=None, pr="")
    assert _sync117.close(RoadmapItem) == ["OWN-08"]
    item = RoadmapItem.objects.get(code="OWN-08")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 5))
    assert item.note == f"قديمة\n{_line117()}"
    assert item.note.count(_line117()) == 1


def test_0117_runs_once_and_noop_on_second_run() -> None:
    _item112("OWN-08", status="todo", progress=0, end_date=None, pr="")
    _sync117.forwards(_Apps106, None)
    _sync117.forwards(_Apps106, None)
    assert _sync117.close(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="OWN-08")
    assert item.note.count(_line117()) == 1


def test_0117_keeps_an_end_date_already_set() -> None:
    from datetime import date

    _item112("OWN-08", status="todo", progress=0, end_date=date(2026, 12, 1), pr="")
    assert _sync117.close(RoadmapItem) == ["OWN-08"]
    item = RoadmapItem.objects.get(code="OWN-08")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 1))


@pytest.mark.parametrize(
    ("status", "progress"),
    [("doing", 50), ("done", 100), ("deferred", 0)],
)
def test_0117_leaves_an_item_not_in_todo_untouched(status: str, progress: int) -> None:
    from datetime import date

    _item112("OWN-08", status=status, progress=progress, end_date=None, pr="#1580")
    assert _sync117.close(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="OWN-08")
    assert (item.status, item.progress, item.end_date, item.note) == (
        status,
        progress,
        None,
        "قديمة",
    )
    assert item.start_date == date(2026, 11, 20)


def test_0117_leaves_pr_start_gate_criterion_and_title_as_they_are() -> None:
    from datetime import date

    _item112("OWN-08", status="todo", progress=0, end_date=None, pr="#1580")
    _sync117.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="OWN-08")
    assert item.pr == "#1580"
    assert item.start_date == date(2026, 11, 20)
    assert item.gate == "owner"
    assert (item.title, item.criterion) == ("بندٌ اختباريّ", "معيارٌ اختباريّ")


def test_0117_does_not_touch_other_items() -> None:
    _item112("OWN-07", status="todo", progress=0, end_date=None, pr="")
    _item112("OWN-09", status="doing", progress=25, end_date=None, pr="")
    _sync117.forwards(_Apps106, None)
    assert (RoadmapItem.objects.get(code="OWN-07").status) == "todo"
    own09 = RoadmapItem.objects.get(code="OWN-09")
    assert (own09.status, own09.progress, own09.end_date, own09.note) == (
        "doing",
        25,
        None,
        "قديمة",
    )


def test_0117_missing_item_and_empty_db_are_noops() -> None:
    _sync117.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync117.close(RoadmapItem) == []
    _item112("REP-08", pr="#1580")
    assert _sync117.close(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-08").note == "قديمة"


def test_0117_spec_code_text_and_dependency_on_0116() -> None:
    assert _sync117.CODE == "OWN-08"
    assert _sync117.TEXT.startswith(
        "قرار المالك بصفته مسؤول حماية البيانات (2026-12-05): إخطار ولي الأمر بغياب الطالب إلزامي"
    )
    assert "المادة 3.4.1.5 (ص30)" in _sync117.TEXT
    assert _sync117.TEXT.endswith("يُغلق بالنصّ والتأكيد المسجَّل (شرط D-04).")
    assert _sync117.Migration.dependencies == [("roadmap", "0116_sync_rep08_batch5_2026_12_05")]


# ── 0118: ملاحظة REP-22 بعد #1606 ونسبة صحّة المجتمع، بلا إغلاق (2026-12-05) ──

_sync118 = importlib.import_module("roadmap.migrations.0118_sync_rep22_2026_12_05")


def _line118() -> str:
    return next(f"{_sync118.STAMP} {text}" for c, _pr, text in _sync118.ITEMS if c == "REP-22")


def test_0118_appends_one_note_to_rep22_and_adds_pr() -> None:
    _item112("REP-22", pr="#1594")
    assert _sync118.sync(RoadmapItem) == ["REP-22"]
    item = RoadmapItem.objects.get(code="REP-22")
    assert item.note == f"قديمة\n{_line118()}"
    assert item.pr == "#1594 #1606"


def test_0118_runs_once_and_noop_on_second_run() -> None:
    _item112("REP-22", pr="#1594")
    _sync118.sync(RoadmapItem)
    assert _sync118.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-22")
    assert item.note.count(_line118()) == 1
    assert item.pr.split().count("#1606") == 1


def test_0118_done_item_is_left_untouched() -> None:
    _item112("REP-22", status="done", progress=100, pr="#1594")
    assert _sync118.sync(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-22")
    assert (item.note, item.pr) == ("قديمة", "#1594")


def test_0118_pr_already_containing_1606_stays_as_it_is() -> None:
    _item112("REP-22", pr="#1594 #1606")
    _sync118.sync(RoadmapItem)
    item = RoadmapItem.objects.get(code="REP-22")
    assert item.pr == "#1594 #1606"
    assert item.note == f"قديمة\n{_line118()}"


def test_0118_leaves_status_progress_dates_gate_title_and_criterion_as_they_are() -> None:
    from datetime import date

    _item112("REP-22", status="doing", progress=60, pr="#1594")
    _sync118.sync(RoadmapItem)
    item = RoadmapItem.objects.get(code="REP-22")
    assert (item.status, item.progress) == ("doing", 60)
    assert item.start_date == date(2026, 11, 20)
    assert item.end_date == date(2026, 12, 2)
    assert item.gate == "owner"
    assert item.title == "بندٌ اختباريّ"
    assert item.criterion == "معيارٌ اختباريّ"


def test_0118_does_not_touch_other_items() -> None:
    _item112("REP-08", pr="#1580")
    _item112("OWN-08", status="todo", progress=0, pr="")
    _sync118.forwards(_Apps106, None)
    for code in ("REP-08", "OWN-08"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.note, item.pr) == ("قديمة", "#1580" if code == "REP-08" else ""), code


def test_0118_missing_item_and_empty_db_are_noops() -> None:
    _sync118.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync118.sync(RoadmapItem) == []
    _item112("REP-08", pr="#1580")
    assert _sync118.sync(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-08").note == "قديمة"


def test_0118_spec_code_text_and_dependency_on_0117() -> None:
    assert [(code, pr) for code, pr, _text in _sync118.ITEMS] == [("REP-22", "#1606")]
    text = _sync118.ITEMS[0][2]
    assert text.startswith("#1606: مدوّنة السلوك CODE_OF_CONDUCT.md")
    assert "صحّة المجتمع في GitHub = 87% (كانت 75%، والمعيار 85% فأكثر)" in text
    assert text.endswith("لا تغيّر في الحالة أو التقدّم.")
    assert _sync118.Migration.dependencies == [("roadmap", "0117_close_own08_2026_12_05")]


# ── 0119: إغلاق REP-22 بعد اكتمال أجزائه ودليل حارس الوسم (2026-12-05) ──

_sync119 = importlib.import_module("roadmap.migrations.0119_close_rep22_2026_12_05")


def _line119() -> str:
    return f"{_sync119.STAMP} {_sync119.TEXT}"


def test_0119_closes_rep22_once_and_adds_the_missing_prs() -> None:
    from datetime import date

    _item112("REP-22", status="doing", progress=60, end_date=None, pr="#1594")
    assert _sync119.close(RoadmapItem) == ["REP-22"]
    item = RoadmapItem.objects.get(code="REP-22")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 5))
    assert item.note == f"قديمة\n{_line119()}"
    assert item.note.count(_line119()) == 1
    assert item.pr == "#1594 #1609 #1611 #1612 #1613 #1614"


def test_0119_runs_once_and_noop_on_second_run() -> None:
    _item112("REP-22", status="doing", progress=60, pr="#1594")
    _sync119.forwards(_Apps106, None)
    _sync119.forwards(_Apps106, None)
    assert _sync119.close(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-22")
    assert item.note.count(_line119()) == 1
    assert item.pr.split().count("#1609") == 1
    assert item.pr == "#1594 #1609 #1611 #1612 #1613 #1614"


def test_0119_keeps_an_end_date_already_set() -> None:
    from datetime import date

    _item112("REP-22", status="doing", progress=60, end_date=date(2026, 12, 2), pr="#1594")
    _sync119.close(RoadmapItem)
    item = RoadmapItem.objects.get(code="REP-22")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 2))


def test_0119_sets_end_date_when_it_was_empty() -> None:
    from datetime import date

    _item112("REP-22", status="todo", progress=0, end_date=None, pr="#1594")
    _sync119.close(RoadmapItem)
    assert RoadmapItem.objects.get(code="REP-22").end_date == date(2026, 12, 5)


def test_0119_done_item_is_left_untouched() -> None:
    from datetime import date

    _item112("REP-22", status="done", progress=100, end_date=None, pr="#1594")
    assert _sync119.close(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-22")
    assert (item.status, item.progress, item.end_date, item.note, item.pr) == (
        "done",
        100,
        None,
        "قديمة",
        "#1594",
    )
    assert item.start_date == date(2026, 11, 20)


def test_0119_adds_only_the_prs_not_yet_present() -> None:
    _item112("REP-22", status="doing", progress=60, pr="#1580 #1611")
    _sync119.close(RoadmapItem)
    assert RoadmapItem.objects.get(code="REP-22").pr == "#1580 #1611 #1609 #1612 #1613 #1614"


def test_0119_pr_that_would_exceed_64_chars_stays_as_it_is() -> None:
    existing = " ".join(f"#{n}" for n in range(1000, 1010))
    assert len(existing) <= 64 and len(f"{existing} #1609 #1611 #1612 #1613 #1614") > 64
    _item112("REP-22", status="doing", progress=60, pr=existing)
    assert _sync119.close(RoadmapItem) == ["REP-22"]
    item = RoadmapItem.objects.get(code="REP-22")
    assert item.pr == existing
    assert item.status == "done"
    assert item.note == f"قديمة\n{_line119()}"


def test_0119_leaves_start_gate_criterion_and_title_as_they_are() -> None:
    from datetime import date

    _item112("REP-22", status="doing", progress=60, pr="#1594")
    _sync119.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-22")
    assert item.start_date == date(2026, 11, 20)
    assert item.gate == "owner"
    assert (item.title, item.criterion) == ("بندٌ اختباريّ", "معيارٌ اختباريّ")


def test_0119_does_not_touch_other_items() -> None:
    _item112("REP-08", status="doing", progress=25, pr="#1580")
    _item112("REP-21", status="doing", progress=25, pr="")
    _sync119.forwards(_Apps106, None)
    for code, pr in (("REP-08", "#1580"), ("REP-21", "")):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.note, item.pr) == ("doing", 25, "قديمة", pr), code


def test_0119_missing_item_and_empty_db_are_noops() -> None:
    _sync119.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync119.close(RoadmapItem) == []
    _item112("REP-08", pr="#1580")
    assert _sync119.close(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="REP-08").note == "قديمة"


def test_0119_spec_code_text_prs_and_dependency_on_0118() -> None:
    assert _sync119.CODE == "REP-22"
    assert _sync119.PRS == "#1609 #1611 #1612 #1613 #1614"
    assert _sync119.TEXT.startswith("يُغلق: أجزاء العنوان والمعيار كلها منجزة.")
    assert "صحّة المجتمع في GitHub = 87% (المعيار 85% فأكثر)" in _sync119.TEXT
    assert "وحارس «وسمُ تعديل البوّابة» (#1612)" in _sync119.TEXT
    assert _sync119.TEXT.endswith("الوسم يضعه المالك بالعُرف لأن الطلبات بحساب واحد.")
    assert _sync119.Migration.dependencies == [("roadmap", "0118_sync_rep22_2026_12_05")]


# ── 0120: إغلاق REP-08 بتنازل المالك، وملاحظة قياس REP-09 دون تغيير حالته (2026-12-05) ──

_sync120 = importlib.import_module("roadmap.migrations.0120_close_rep08_note_rep09_2026_12_05")


def _line120(text: str) -> str:
    return f"{_sync120.STAMP} {text}"


def test_0120_closes_rep08_once_and_adds_the_missing_prs() -> None:
    from datetime import date

    _item112("REP-08", status="doing", progress=25, end_date=None, pr="#1580")
    assert _sync120.close_rep08(RoadmapItem) == ["REP-08"]
    item = RoadmapItem.objects.get(code="REP-08")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 5))
    assert item.note == f"قديمة\n{_line120(_sync120.REP08_TEXT)}"
    assert item.note.count(_line120(_sync120.REP08_TEXT)) == 1
    assert item.pr == "#1580 #1602 #1603 #1604 #1605"


def test_0120_runs_twice_without_repeating_anything() -> None:
    _item112("REP-08", status="doing", progress=25, pr="#1580")
    _item112("REP-09", status="doing", progress=40, pr="#1595")
    _sync120.forwards(_Apps106, None)
    _sync120.forwards(_Apps106, None)
    assert _sync120.close_rep08(RoadmapItem) == []
    assert _sync120.note_rep09(RoadmapItem) == []
    rep08 = RoadmapItem.objects.get(code="REP-08")
    rep09 = RoadmapItem.objects.get(code="REP-09")
    assert rep08.note.count(_line120(_sync120.REP08_TEXT)) == 1
    assert rep09.note.count(_line120(_sync120.REP09_TEXT)) == 1
    assert rep08.pr == "#1580 #1602 #1603 #1604 #1605"
    assert rep08.pr.split().count("#1602") == 1


def test_0120_keeps_an_end_date_already_set() -> None:
    from datetime import date

    _item112("REP-08", status="doing", progress=25, end_date=date(2026, 12, 2), pr="#1580")
    _sync120.close_rep08(RoadmapItem)
    item = RoadmapItem.objects.get(code="REP-08")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 2))


def test_0120_done_rep08_is_left_untouched() -> None:
    from datetime import date

    _item112("REP-08", status="done", progress=100, end_date=None, pr="#1580")
    assert _sync120.close_rep08(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-08")
    assert (item.status, item.progress, item.end_date, item.note, item.pr) == (
        "done",
        100,
        None,
        "قديمة",
        "#1580",
    )
    assert item.start_date == date(2026, 11, 20)


def test_0120_pr_that_would_exceed_64_chars_stays_as_it_is() -> None:
    existing = " ".join(f"#{n}" for n in range(1000, 1010))
    assert len(existing) <= 64 and len(f"{existing} #1602 #1603 #1604 #1605") > 64
    _item112("REP-08", status="doing", progress=25, pr=existing)
    assert _sync120.close_rep08(RoadmapItem) == ["REP-08"]
    item = RoadmapItem.objects.get(code="REP-08")
    assert item.pr == existing
    assert item.status == "done"
    assert item.note == f"قديمة\n{_line120(_sync120.REP08_TEXT)}"


def test_0120_rep09_gets_one_note_and_keeps_status_progress_dates_and_pr() -> None:
    from datetime import date

    _item112("REP-09", status="doing", progress=40, end_date=None, pr="#1595")
    assert _sync120.note_rep09(RoadmapItem) == ["REP-09"]
    item = RoadmapItem.objects.get(code="REP-09")
    assert (item.status, item.progress, item.end_date, item.pr) == ("doing", 40, None, "#1595")
    assert item.note == f"قديمة\n{_line120(_sync120.REP09_TEXT)}"
    assert item.start_date == date(2026, 11, 20)


def test_0120_done_rep09_is_left_untouched() -> None:
    _item112("REP-09", status="done", progress=100, pr="#1595")
    assert _sync120.note_rep09(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-09")
    assert (item.status, item.progress, item.note, item.pr) == ("done", 100, "قديمة", "#1595")


def test_0120_leaves_start_gate_criterion_and_title_as_they_are() -> None:
    _item112("REP-08", status="doing", progress=25, pr="#1580")
    _item112("REP-09", status="doing", progress=40, pr="#1595")
    _sync120.forwards(_Apps106, None)
    for code in ("REP-08", "REP-09"):
        item = RoadmapItem.objects.get(code=code)
        assert item.start_date.isoformat() == "2026-11-20", code
        assert item.gate == "owner", code
        assert (item.title, item.criterion) == ("بندٌ اختباريّ", "معيارٌ اختباريّ"), code


def test_0120_does_not_touch_other_items() -> None:
    _item112("REP-21", status="doing", progress=25, pr="")
    _sync120.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-21")
    assert (item.status, item.progress, item.note, item.pr) == ("doing", 25, "قديمة", "")


def test_0120_one_missing_item_does_not_block_the_other() -> None:
    _item112("REP-09", status="doing", progress=40, pr="#1595")
    _sync120.forwards(_Apps106, None)
    assert RoadmapItem.objects.get(code="REP-09").note.count(_line120(_sync120.REP09_TEXT)) == 1
    assert not RoadmapItem.objects.filter(code="REP-08").exists()
    RoadmapItem.objects.all().delete()
    _item112("REP-08", status="doing", progress=25, pr="#1580")
    _sync120.forwards(_Apps106, None)
    assert RoadmapItem.objects.get(code="REP-08").status == "done"
    assert not RoadmapItem.objects.filter(code="REP-09").exists()


def test_0120_empty_database_is_a_noop() -> None:
    _sync120.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync120.close_rep08(RoadmapItem) == []
    assert _sync120.note_rep09(RoadmapItem) == []


def test_0120_spec_codes_prs_texts_and_dependency_on_0119() -> None:
    assert _sync120.REP08 == "REP-08"
    assert _sync120.REP09 == "REP-09"
    assert _sync120.REP08_PRS == "#1602 #1603 #1604 #1605"
    assert _sync120.REP08_TEXT.startswith("يُغلق بقرار المالك (2026-12-05) باختياره «إغلاق بتنازلك»")
    assert _sync120.REP08_TEXT.endswith("وتتبع REP-09 والصيانة الدورية.")
    assert _sync120.REP09_TEXT.startswith("قرار المالك (2026-12-05): يبقى البند مفتوحًا")
    assert _sync120.REP09_TEXT.endswith("لا تغيّر في الحالة أو التقدّم.")
    assert _sync120.Migration.dependencies == [("roadmap", "0119_close_rep22_2026_12_05")]


# ── 0121: إغلاق REP-16 بقرار المالك «يبقى قراري، ويُغلق البند» (2026-12-06) ──

_sync121 = importlib.import_module("roadmap.migrations.0121_close_rep16_2026_12_06")


def _line121(text: str) -> str:
    return f"{_sync121.STAMP} {text}"


def test_0121_closes_rep16_once_and_adds_the_pr() -> None:
    from datetime import date

    _item112("REP-16", status="doing", progress=90, end_date=None, pr="#1590")
    assert _sync121.close_rep16(RoadmapItem) == ["REP-16"]
    item = RoadmapItem.objects.get(code="REP-16")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 6))
    assert item.note == f"قديمة\n{_line121(_sync121.REP16_TEXT)}"
    assert item.note.count(_line121(_sync121.REP16_TEXT)) == 1
    assert item.pr == "#1590 #1596"


def test_0121_runs_twice_without_repeating_the_note_or_the_pr() -> None:
    _item112("REP-16", status="doing", progress=90, end_date=None, pr="#1590")
    _sync121.forwards(_Apps106, None)
    _sync121.forwards(_Apps106, None)
    assert _sync121.close_rep16(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-16")
    assert item.note.count(_line121(_sync121.REP16_TEXT)) == 1
    assert item.pr.split().count("#1596") == 1
    assert item.pr == "#1590 #1596"


def test_0121_keeps_an_end_date_already_set() -> None:
    from datetime import date

    _item112("REP-16", status="doing", progress=90, end_date=date(2026, 12, 2), pr="#1590")
    _sync121.close_rep16(RoadmapItem)
    item = RoadmapItem.objects.get(code="REP-16")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 2))


def test_0121_done_rep16_is_left_untouched() -> None:
    from datetime import date

    _item112("REP-16", status="done", progress=100, end_date=None, pr="#1590")
    assert _sync121.close_rep16(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-16")
    assert (item.status, item.progress, item.end_date, item.note, item.pr) == (
        "done",
        100,
        None,
        "قديمة",
        "#1590",
    )
    assert item.start_date == date(2026, 11, 20)


def test_0121_pr_already_holding_1596_does_not_repeat_it() -> None:
    _item112("REP-16", status="doing", progress=90, end_date=None, pr="#1596")
    assert _sync121.close_rep16(RoadmapItem) == ["REP-16"]
    assert RoadmapItem.objects.get(code="REP-16").pr == "#1596"


def test_0121_pr_that_would_exceed_64_chars_stays_as_it_is() -> None:
    existing = " ".join(f"#{n}" for n in range(1000, 1010))
    assert len(existing) <= 64 and len(f"{existing} #1596") > 64
    _item112("REP-16", status="doing", progress=90, end_date=None, pr=existing)
    assert _sync121.close_rep16(RoadmapItem) == ["REP-16"]
    item = RoadmapItem.objects.get(code="REP-16")
    assert item.pr == existing
    assert item.status == "done"
    assert item.note == f"قديمة\n{_line121(_sync121.REP16_TEXT)}"


def test_0121_leaves_start_gate_criterion_and_title_as_they_are() -> None:
    _item112("REP-16", status="doing", progress=90, end_date=None, pr="#1590")
    _sync121.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-16")
    assert item.start_date.isoformat() == "2026-11-20"
    assert item.gate == "owner"
    assert (item.title, item.criterion) == ("بندٌ اختباريّ", "معيارٌ اختباريّ")


def test_0121_does_not_touch_other_items() -> None:
    _item112("REP-15", status="doing", progress=40, end_date=None, pr="#1595")
    _item112("REP-09", status="doing", progress=40, end_date=None, pr="#1595")
    _sync121.forwards(_Apps106, None)
    for code in ("REP-15", "REP-09"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.note, item.pr) == (
            "doing",
            40,
            "قديمة",
            "#1595",
        ), code


def test_0121_empty_database_and_missing_item_are_noops() -> None:
    _sync121.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync121.close_rep16(RoadmapItem) == []
    _item112("REP-09", status="doing", progress=40, pr="#1595")
    _sync121.forwards(_Apps106, None)
    assert not RoadmapItem.objects.filter(code="REP-16").exists()


def test_0121_spec_codes_pr_text_and_dependency_on_0120() -> None:
    assert _sync121.REP16 == "REP-16"
    assert _sync121.REP16_PR == "#1596"
    assert _sync121.REP16_TEXT.startswith(
        "يُغلق بقرار المالك (2026-12-06) باختياره «يبقى قراري، ويُغلق البند»"
    )
    assert _sync121.REP16_TEXT.endswith("مقيس 2026-12-04) لا اختبار.")
    assert _sync121.Migration.dependencies == [
        ("roadmap", "0120_close_rep08_note_rep09_2026_12_05")
    ]


# ── 0122: ملاحظة تقدّم REP-15 بعد #1619 دون إغلاق البند (2026-12-07) ──

_sync122 = importlib.import_module("roadmap.migrations.0122_sync_rep15_2026_12_07")


def _line122(text: str) -> str:
    return f"{_sync122.STAMP} {text}"


def test_0122_todo_becomes_doing_once_and_adds_both_prs() -> None:
    _item112("REP-15", status="todo", progress=0, pr="#1580")
    assert _sync122.note_rep15(RoadmapItem) == ["REP-15"]
    item = RoadmapItem.objects.get(code="REP-15")
    assert item.status == "doing"
    assert item.note == f"قديمة\n{_line122(_sync122.REP15_TEXT)}"
    assert item.note.count(_line122(_sync122.REP15_TEXT)) == 1
    assert item.pr == "#1580 #1619 #1595"


def test_0122_doing_and_blocked_keep_their_status_but_get_the_note_and_prs() -> None:
    for status in ("doing", "blocked"):
        _item112("REP-15", status=status, progress=25, pr="#1580")
        assert _sync122.note_rep15(RoadmapItem) == ["REP-15"], status
        item = RoadmapItem.objects.get(code="REP-15")
        assert item.status == status
        assert item.note == f"قديمة\n{_line122(_sync122.REP15_TEXT)}"
        assert item.pr == "#1580 #1619 #1595"
        RoadmapItem.objects.filter(code="REP-15").delete()


def test_0122_runs_twice_without_repeating_the_note_or_the_prs() -> None:
    _item112("REP-15", status="todo", progress=0, pr="#1580")
    _sync122.forwards(_Apps106, None)
    _sync122.forwards(_Apps106, None)
    assert _sync122.note_rep15(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-15")
    assert item.note.count(_line122(_sync122.REP15_TEXT)) == 1
    assert item.pr.split().count("#1619") == 1
    assert item.pr.split().count("#1595") == 1
    assert item.pr == "#1580 #1619 #1595"


def test_0122_pr_already_holding_both_numbers_is_not_repeated() -> None:
    _item112("REP-15", status="doing", progress=25, pr="#1595 #1619")
    assert _sync122.note_rep15(RoadmapItem) == ["REP-15"]
    assert RoadmapItem.objects.get(code="REP-15").pr == "#1595 #1619"


def test_0122_done_rep15_is_left_untouched() -> None:
    _item112("REP-15", status="done", progress=100, end_date=None, pr="#1580")
    assert _sync122.note_rep15(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-15")
    assert (item.status, item.progress, item.end_date, item.note, item.pr) == (
        "done",
        100,
        None,
        "قديمة",
        "#1580",
    )


def test_0122_pr_that_would_exceed_64_chars_stays_as_it_is() -> None:
    existing = " ".join(f"#{n}" for n in range(1000, 1010))
    assert len(existing) <= 64 and len(f"{existing} #1619 #1595") > 64
    _item112("REP-15", status="todo", progress=0, pr=existing)
    assert _sync122.note_rep15(RoadmapItem) == ["REP-15"]
    item = RoadmapItem.objects.get(code="REP-15")
    assert item.pr == existing
    assert item.status == "doing"
    assert item.note == f"قديمة\n{_line122(_sync122.REP15_TEXT)}"


def test_0122_leaves_progress_dates_gate_criterion_and_title_as_they_are() -> None:
    from datetime import date

    _item112("REP-15", status="todo", progress=0, pr="#1580")
    _sync122.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-15")
    assert (item.progress, item.start_date, item.end_date) == (
        0,
        date(2026, 11, 20),
        date(2026, 12, 2),
    )
    assert item.gate == "owner"
    assert (item.title, item.criterion, item.lane) == (
        "بندٌ اختباريّ",
        "معيارٌ اختباريّ",
        "ops",
    )


def test_0122_does_not_touch_other_items() -> None:
    _item112("REP-16", status="todo", progress=0, pr="#1596")
    _item112("REP-09", status="doing", progress=40, note="قديمة", pr="#1595")
    _sync122.forwards(_Apps106, None)
    for code, status, progress, pr in (
        ("REP-16", "todo", 0, "#1596"),
        ("REP-09", "doing", 40, "#1595"),
    ):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.note, item.pr) == (
            status,
            progress,
            "قديمة",
            pr,
        ), code


def test_0122_empty_database_and_missing_item_are_noops() -> None:
    _sync122.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync122.note_rep15(RoadmapItem) == []
    _item112("REP-09", status="doing", progress=40, pr="#1595")
    _sync122.forwards(_Apps106, None)
    assert not RoadmapItem.objects.filter(code="REP-15").exists()


def test_0122_spec_codes_prs_text_and_dependency_on_0121() -> None:
    assert _sync122.REP15 == "REP-15"
    assert _sync122.REP15_PRS == "#1619 #1595"
    assert _sync122.REP15_TEXT.startswith("#1619: وظيفة النسخ تفشل صراحةً")
    assert _sync122.REP15_TEXT.endswith("**باقٍ:** حذفه، وRK10 = 0 بالأداة، ثم الإغلاق.")
    assert _sync122.Migration.dependencies == [("roadmap", "0121_close_rep16_2026_12_06")]


# ── 0123: REP-13 قيد التنفيذ وتصحيح ملاحظة REP-15 دون إغلاق (2026-12-07) ──

_sync123 = importlib.import_module("roadmap.migrations.0123_sync_rep13_rep15_2026_12_07")


def _line123(text: str) -> str:
    return f"{_sync123.STAMP} {text}"


def test_0123_rep13_todo_becomes_doing_once_and_gets_its_note() -> None:
    _item112("REP-13", status="todo", progress=0, pr="#1580")
    _sync123.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-13")
    assert item.status == "doing"
    assert item.note == f"قديمة\n{_line123(_sync123.REP13_TEXT)}"
    assert item.note.count(_line123(_sync123.REP13_TEXT)) == 1


def test_0123_rep13_doing_and_blocked_keep_their_status_but_get_the_note() -> None:
    for status in ("doing", "blocked"):
        _item112("REP-13", status=status, progress=25)
        assert _sync123.forwards(_Apps106, None) is None
        item = RoadmapItem.objects.get(code="REP-13")
        assert item.status == status, status
        assert item.note == f"قديمة\n{_line123(_sync123.REP13_TEXT)}", status
        RoadmapItem.objects.filter(code="REP-13").delete()


def test_0123_rep15_keeps_any_non_done_status_and_gets_the_correction_once() -> None:
    for status in ("todo", "doing", "blocked"):
        _item112("REP-15", status=status, progress=25, pr="#1580")
        _sync123.forwards(_Apps106, None)
        item = RoadmapItem.objects.get(code="REP-15")
        assert item.status == status, status
        assert item.note == f"قديمة\n{_line123(_sync123.REP15_TEXT)}", status
        assert item.pr == "#1580", status
        RoadmapItem.objects.filter(code="REP-15").delete()


def test_0123_runs_twice_without_repeating_any_line() -> None:
    _item112("REP-13", status="todo", progress=0)
    _item112("REP-15", status="todo", progress=0)
    _sync123.forwards(_Apps106, None)
    _sync123.forwards(_Apps106, None)
    assert _sync123._sync_one(RoadmapItem, "REP-13", _sync123.REP13_TEXT, True) == []
    assert _sync123._sync_one(RoadmapItem, "REP-15", _sync123.REP15_TEXT, False) == []
    for code, text in (("REP-13", _sync123.REP13_TEXT), ("REP-15", _sync123.REP15_TEXT)):
        note = RoadmapItem.objects.get(code=code).note
        assert note.count(_line123(text)) == 1, code


def test_0123_developer_note_is_kept_and_the_line_is_appended() -> None:
    _item112("REP-13", status="doing", progress=25, note="ملاحظة المطوّر")
    _sync123.forwards(_Apps106, None)
    assert RoadmapItem.objects.get(code="REP-13").note == (
        f"ملاحظة المطوّر\n{_line123(_sync123.REP13_TEXT)}"
    )


def test_0123_done_items_are_left_untouched() -> None:
    for code in ("REP-13", "REP-15"):
        _item112(code, status="done", progress=100, end_date=None, pr="#1580")
    _sync123.forwards(_Apps106, None)
    for code in ("REP-13", "REP-15"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.end_date, item.note, item.pr) == (
            "done",
            100,
            None,
            "قديمة",
            "#1580",
        ), code


def test_0123_leaves_progress_dates_gate_criterion_and_title_as_they_are() -> None:
    from datetime import date

    _item112("REP-13", status="todo", progress=0, pr="#1580")
    _item112("REP-15", status="todo", progress=0, pr="#1580")
    _sync123.forwards(_Apps106, None)
    for code in ("REP-13", "REP-15"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.progress, item.start_date, item.end_date) == (
            0,
            date(2026, 11, 20),
            date(2026, 12, 2),
        ), code
        assert item.gate == "owner", code
        assert (item.title, item.criterion, item.lane, item.pr) == (
            "بندٌ اختباريّ",
            "معيارٌ اختباريّ",
            "ops",
            "#1580",
        ), code


def test_0123_does_not_touch_other_items() -> None:
    _item112("REP-16", status="todo", progress=0, pr="#1596")
    _item112("REP-09", status="doing", progress=40, note="قديمة", pr="#1595")
    _sync123.forwards(_Apps106, None)
    for code, status, progress, pr in (
        ("REP-16", "todo", 0, "#1596"),
        ("REP-09", "doing", 40, "#1595"),
    ):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.note, item.pr) == (
            status,
            progress,
            "قديمة",
            pr,
        ), code


def test_0123_empty_database_and_missing_items_are_noops() -> None:
    _sync123.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    _item112("REP-09", status="doing", progress=40, pr="#1595")
    _sync123.forwards(_Apps106, None)
    assert not RoadmapItem.objects.filter(code__in=["REP-13", "REP-15"]).exists()
    assert RoadmapItem.objects.get(code="REP-09").note == "قديمة"


def test_0123_one_missing_item_does_not_block_the_other() -> None:
    _item112("REP-15", status="todo", progress=0, pr="#1580")
    _sync123.forwards(_Apps106, None)
    assert not RoadmapItem.objects.filter(code="REP-13").exists()
    assert RoadmapItem.objects.get(code="REP-15").note == (
        f"قديمة\n{_line123(_sync123.REP15_TEXT)}"
    )


def test_0123_public_text_has_no_local_path_host_or_long_hex() -> None:
    import re

    for text in (_sync123.REP13_TEXT, _sync123.REP15_TEXT):
        assert not re.search(r"[A-Za-z]:[\\/]", text)
        assert "/Users/" not in text
        assert not re.search(r"[a-z0-9-]+\.[a-z]{2,}", text, re.IGNORECASE)
        assert not re.search(r"[0-9a-fA-F]{7,}", text)


def test_0123_spec_codes_texts_and_dependency_on_0122() -> None:
    assert _sync123.REP13 == "REP-13"
    assert _sync123.REP15 == "REP-15"
    assert _sync123.STAMP == "[2026-12-07]"
    assert _sync123.REP13_TEXT.startswith("أُعيدت كتابة تاريخ المستودع")
    assert _sync123.REP13_TEXT.endswith("ثم التحقّق منه والإغلاق.")
    assert _sync123.REP15_TEXT.startswith("تصحيح لسطر 2026-12-07 (#1619)")
    assert _sync123.REP15_TEXT.endswith("بقية السطر كما هي.")
    assert _sync123.Migration.dependencies == [("roadmap", "0122_sync_rep15_2026_12_07")]


# ── 0124: إغلاق REP-20 تمرين التراجع وتسجيل RK9 = 1 (2026-12-08) ──

_sync124 = importlib.import_module("roadmap.migrations.0124_close_rep20_2026_12_08")


class _Apps124:
    @staticmethod
    def get_model(_app: str, name: str) -> object:
        return {"RoadmapItem": RoadmapItem, "RoadmapKpi": RoadmapKpi}[name]


def _line124(text: str) -> str:
    return f"{_sync124.STAMP} {text}"


def _rk9(**over: object) -> RoadmapKpi:
    from datetime import date

    fields: dict[str, object] = {
        "name": "تمارين التراجع الناجحة (آخر 90 يوماً)",
        "baseline": 0.0,
        "target": 2.0,
        "current": 0.0,
        "direction": "up",
        "source": "قياس سابق",
        "measured_at": date(2026, 12, 1),
        "history": [{"d": "2026-12-01", "v": 0}],
    }
    fields.update(over)
    return RoadmapKpi.objects.create(code="RK9", lane="ops", **fields)


def test_0124_closes_rep20_once_and_adds_the_pr() -> None:
    from datetime import date

    _item112("REP-20", status="doing", progress=90, end_date=None, pr="#1580")
    assert _sync124.close_rep20(RoadmapItem) == ["REP-20"]
    item = RoadmapItem.objects.get(code="REP-20")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 8))
    assert item.note == f"قديمة\n{_line124(_sync124.REP20_TEXT)}"
    assert item.pr == "#1580 #1629"


def test_0124_runs_twice_without_repeating_the_note_pr_or_the_point() -> None:
    _item112("REP-20", status="doing", progress=90, end_date=None, pr="#1580")
    _rk9()
    _sync124.forwards(_Apps124, None)
    _sync124.forwards(_Apps124, None)
    assert _sync124.close_rep20(RoadmapItem) == []
    assert _sync124.record_rk9(RoadmapKpi) == []
    item = RoadmapItem.objects.get(code="REP-20")
    assert item.note.count(_line124(_sync124.REP20_TEXT)) == 1
    assert item.pr.split().count("#1629") == 1
    kpi = RoadmapKpi.objects.get(code="RK9")
    assert kpi.source.count(_sync124.RK9_SOURCE) == 1
    assert kpi.history.count({"d": "2026-12-08", "v": 1}) == 1
    assert len(kpi.history) == 2


def test_0124_done_rep20_is_left_untouched() -> None:
    from datetime import date

    _item112("REP-20", status="done", progress=100, end_date=None, pr="#1629")
    assert _sync124.close_rep20(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-20")
    assert (item.status, item.progress, item.end_date, item.note, item.pr) == (
        "done",
        100,
        None,
        "قديمة",
        "#1629",
    )
    assert item.start_date == date(2026, 11, 20)


def test_0124_keeps_an_end_date_already_set() -> None:
    from datetime import date

    _item112("REP-20", status="doing", progress=90, end_date=date(2026, 12, 2), pr="#1580")
    _sync124.close_rep20(RoadmapItem)
    item = RoadmapItem.objects.get(code="REP-20")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 2))


def test_0124_pr_that_would_exceed_64_chars_stays_as_it_is() -> None:
    existing = " ".join(f"#{n}" for n in range(1000, 1010))
    assert len(existing) <= 64 and len(f"{existing} #1629") > 64
    _item112("REP-20", status="doing", progress=90, end_date=None, pr=existing)
    assert _sync124.close_rep20(RoadmapItem) == ["REP-20"]
    item = RoadmapItem.objects.get(code="REP-20")
    assert item.pr == existing
    assert item.status == "done"


def test_0124_leaves_start_gate_criterion_and_title_as_they_are() -> None:
    from datetime import date

    _item112("REP-20", status="doing", progress=90, end_date=None, pr="#1580")
    _sync124.forwards(_Apps124, None)
    item = RoadmapItem.objects.get(code="REP-20")
    assert (item.start_date, item.gate, item.title, item.criterion) == (
        date(2026, 11, 20),
        "owner",
        "بندٌ اختباريّ",
        "معيارٌ اختباريّ",
    )


def test_0124_rk9_at_zero_becomes_one_with_one_point_and_source() -> None:
    from datetime import date

    _rk9(current=0.0, history=[], measured_at=None)
    assert _sync124.record_rk9(RoadmapKpi) == ["RK9"]
    kpi = RoadmapKpi.objects.get(code="RK9")
    assert (kpi.current, kpi.measured_at) == (1, date(2026, 12, 8))
    assert kpi.history == [{"d": "2026-12-08", "v": 1}]
    assert kpi.source == f"قياس سابق ({_sync124.RK9_SOURCE})"
    assert (kpi.baseline, kpi.target, kpi.direction) == (0.0, 2.0, "up")


def test_0124_rk9_with_no_value_becomes_one() -> None:
    _rk9(current=None, history=[])
    assert _sync124.record_rk9(RoadmapKpi) == ["RK9"]
    assert RoadmapKpi.objects.get(code="RK9").current == 1


def test_0124_rk9_at_one_or_more_is_left_untouched() -> None:
    from datetime import date

    _rk9(current=1.0, measured_at=date(2026, 12, 1), source="قياس سابق")
    assert _sync124.record_rk9(RoadmapKpi) == []
    kpi = RoadmapKpi.objects.get(code="RK9")
    assert (kpi.current, kpi.measured_at, kpi.source) == (1.0, date(2026, 12, 1), "قياس سابق")
    assert kpi.history == [{"d": "2026-12-01", "v": 0}]


def test_0124_rk9_source_at_the_limit_keeps_the_reference_within_255() -> None:
    _rk9(source="س" * 250)
    _sync124.record_rk9(RoadmapKpi)
    source = RoadmapKpi.objects.get(code="RK9").source
    assert f"({_sync124.RK9_SOURCE})" in source and len(source) <= 255


def test_0124_does_not_touch_other_items_kpis_or_fields() -> None:
    from datetime import date

    _item112("REP-20", status="doing", progress=90, end_date=None, pr="#1580")
    _item112("REP-19", status="doing", progress=40, end_date=None, pr="#1595")
    _rk9(current=0.0)
    RoadmapKpi.objects.create(
        code="RK7",
        lane="ops",
        name="مؤشّر آخر",
        baseline=6.0,
        current=6.0,
        direction="down",
        source="s",
        measured_at=date(2026, 12, 1),
        history=[],
    )
    _sync124.forwards(_Apps124, None)
    other = RoadmapItem.objects.get(code="REP-19")
    assert (other.status, other.progress, other.note, other.pr) == ("doing", 40, "قديمة", "#1595")
    rk7 = RoadmapKpi.objects.get(code="RK7")
    assert (rk7.current, rk7.measured_at, rk7.source, rk7.history) == (
        6.0,
        date(2026, 12, 1),
        "s",
        [],
    )


def test_0124_missing_rep20_does_not_block_rk9_and_empty_database_is_a_noop() -> None:
    _sync124.forwards(_Apps124, None)
    assert RoadmapItem.objects.count() == 0 and RoadmapKpi.objects.count() == 0
    assert _sync124.close_rep20(RoadmapItem) == []
    assert _sync124.record_rk9(RoadmapKpi) == []
    _rk9(current=0.0)
    _sync124.forwards(_Apps124, None)
    assert not RoadmapItem.objects.filter(code="REP-20").exists()
    assert RoadmapKpi.objects.get(code="RK9").current == 1


def test_0124_spec_codes_texts_and_dependency_on_0123() -> None:
    from datetime import date

    assert _sync124.REP20 == "REP-20" and _sync124.REP20_PR == "#1629"
    assert _sync124.STAMP == "[2026-12-08]"
    assert _sync124.REP20_TEXT.startswith("يُغلق بأمر المالك 2026-12-08:")
    assert _sync124.REP20_TEXT.endswith("لم يُجرَّب:** تراجع فعلي على الإنتاج.")
    assert _sync124.RK9 == "RK9" and _sync124.RK9_VALUE == 1
    assert _sync124.RK9_DATE == date(2026, 12, 8)
    assert _sync124.Migration.dependencies == [("roadmap", "0123_sync_rep13_rep15_2026_12_07")]


# ── 0125: قرارات المالك في SCH-13 وU-23 وPUL-04 (2026-12-08) ──

_sync125 = importlib.import_module("roadmap.migrations.0125_owner_decisions_2026_12_08")


class _Apps125:
    @staticmethod
    def get_model(_app: str, name: str) -> object:
        return {"RoadmapItem": RoadmapItem}[name]


def _line125(text: str) -> str:
    return f"{_sync125.STAMP} {text}"


def test_0125_sch13_doing_becomes_deferred_once_and_keeps_progress_and_dates() -> None:
    from datetime import date

    _item112("SCH-13", status="doing", progress=25)
    assert _sync125.defer_sch13(RoadmapItem) == ["SCH-13"]
    item = RoadmapItem.objects.get(code="SCH-13")
    assert (item.status, item.progress) == ("deferred", 25)
    assert (item.start_date, item.end_date) == (date(2026, 11, 20), date(2026, 12, 2))
    assert item.note == f"قديمة\n{_line125(_sync125.SCH13_TEXT)}"
    assert _sync125.defer_sch13(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="SCH-13").note.count(_line125(_sync125.SCH13_TEXT)) == 1


def test_0125_sch13_done_or_deferred_is_left_untouched() -> None:
    for status in ("done", "deferred"):
        _item112("SCH-13", status=status, progress=100 if status == "done" else 25)
        assert _sync125.defer_sch13(RoadmapItem) == [], status
        item = RoadmapItem.objects.get(code="SCH-13")
        assert (item.status, item.note) == (status, "قديمة"), status
        RoadmapItem.objects.filter(code="SCH-13").delete()


def test_0125_u23_todo_gets_only_the_note_once_and_keeps_status_and_dates() -> None:
    from datetime import date

    _item112("U-23", status="todo", progress=0)
    assert _sync125.note_u23(RoadmapItem) == ["U-23"]
    assert _sync125.note_u23(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="U-23")
    assert (item.status, item.progress) == ("todo", 0)
    assert (item.start_date, item.end_date) == (date(2026, 11, 20), date(2026, 12, 2))
    assert item.note == f"قديمة\n{_line125(_sync125.U23_TEXT)}"
    assert item.note.count(_line125(_sync125.U23_TEXT)) == 1


def test_0125_u23_done_is_left_untouched() -> None:
    _item112("U-23", status="done", progress=100)
    assert _sync125.note_u23(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="U-23")
    assert (item.status, item.progress, item.note) == ("done", 100, "قديمة")


def test_0125_pul04_owner_gate_is_lifted_once_and_gets_its_note() -> None:
    _item112("PUL-04", status="todo", progress=0, gate="owner")
    assert _sync125.lift_pul04_gate(RoadmapItem) == ["PUL-04"]
    assert _sync125.lift_pul04_gate(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="PUL-04")
    assert (item.gate, item.status, item.progress) == ("", "todo", 0)
    assert item.note == f"قديمة\n{_line125(_sync125.PUL04_TEXT)}"
    assert item.note.count(_line125(_sync125.PUL04_TEXT)) == 1


def test_0125_pul04_with_empty_gate_is_left_untouched() -> None:
    _item112("PUL-04", status="todo", progress=0, gate="")
    assert _sync125.lift_pul04_gate(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="PUL-04")
    assert (item.gate, item.note) == ("", "قديمة")


def test_0125_runs_twice_without_repeating_any_line() -> None:
    _item112("SCH-13", status="doing", progress=25)
    _item112("U-23", status="todo", progress=0)
    _item112("PUL-04", status="todo", progress=0, gate="owner")
    _sync125.forwards(_Apps125, None)
    _sync125.forwards(_Apps125, None)
    for code, text in (
        ("SCH-13", _sync125.SCH13_TEXT),
        ("U-23", _sync125.U23_TEXT),
        ("PUL-04", _sync125.PUL04_TEXT),
    ):
        note = RoadmapItem.objects.get(code=code).note
        assert note.count(_line125(text)) == 1, code


def test_0125_does_not_touch_other_items_or_other_fields() -> None:
    from datetime import date

    _item112("SCH-12", status="doing", progress=40, gate="owner")
    _item112("PUL-01", status="todo", progress=0, gate="owner")
    _sync125.forwards(_Apps125, None)
    sch12 = RoadmapItem.objects.get(code="SCH-12")
    assert (sch12.status, sch12.progress, sch12.gate, sch12.note) == (
        "doing",
        40,
        "owner",
        "قديمة",
    )
    assert (sch12.start_date, sch12.end_date) == (date(2026, 11, 20), date(2026, 12, 2))
    pul01 = RoadmapItem.objects.get(code="PUL-01")
    assert (pul01.status, pul01.progress, pul01.gate, pul01.note) == (
        "todo",
        0,
        "owner",
        "قديمة",
    )


def test_0125_changes_only_the_fields_it_owns_for_the_three_items() -> None:
    from datetime import date

    _item112("SCH-13", status="doing", progress=25)
    _item112("U-23", status="todo", progress=0)
    _item112("PUL-04", status="todo", progress=0, gate="owner")
    _sync125.forwards(_Apps125, None)
    for code in ("SCH-13", "U-23", "PUL-04"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.title, item.criterion, item.lane, item.pr) == (
            "بندٌ اختباريّ",
            "معيارٌ اختباريّ",
            "ops",
            "#1580",
        ), code
        assert (item.start_date, item.end_date) == (
            date(2026, 11, 20),
            date(2026, 12, 2),
        ), code


def test_0125_missing_items_do_not_block_and_empty_database_is_a_noop() -> None:
    _sync125.forwards(_Apps125, None)
    assert RoadmapItem.objects.count() == 0
    _item112("U-23", status="todo", progress=0)
    _sync125.forwards(_Apps125, None)
    assert not RoadmapItem.objects.filter(code__in=["SCH-13", "PUL-04"]).exists()
    assert RoadmapItem.objects.get(code="U-23").note == f"قديمة\n{_line125(_sync125.U23_TEXT)}"


def test_0125_public_texts_have_no_local_path_host_or_long_hex() -> None:
    import re

    for text in (_sync125.SCH13_TEXT, _sync125.U23_TEXT, _sync125.PUL04_TEXT):
        assert not re.search(r"[A-Za-z]:[\\/]", text)
        assert "/Users/" not in text
        assert not re.search(r"[a-z0-9-]+\.[a-z]{2,}", text, re.IGNORECASE)
        assert not re.search(r"[0-9a-fA-F]{7,}", text)


def test_0125_spec_codes_texts_and_dependency_on_0124() -> None:
    assert _sync125.SCH13 == "SCH-13" and _sync125.U23 == "U-23" and _sync125.PUL04 == "PUL-04"
    assert _sync125.STAMP == "[2026-12-08]"
    assert _sync125.SCH13_TEXT.startswith("يؤجَّل بقرار المالك 2026-12-08:")
    assert _sync125.SCH13_TEXT.endswith("ويُستأنف بقرار منه.")
    assert _sync125.U23_TEXT.startswith("قرار المالك 2026-12-08: يبدأ بعد اختبارات الفصل الأول")
    assert _sync125.U23_TEXT.endswith("ويُحدَّد موعده في يناير 2027.")
    assert _sync125.PUL04_TEXT.startswith("إذن المالك 2026-12-08 بمدخلَي Beat الجديدين")
    assert _sync125.PUL04_TEXT.endswith("ويبقى معتمدًا على PUL-01.")
    assert _sync125.Migration.dependencies == [("roadmap", "0124_close_rep20_2026_12_08")]


# ── 0126: إغلاق REP-02 بتنازل، وحسم RD4، وملاحظة PUL-01 برقم #1633 (2026-12-09) ──

_sync126 = importlib.import_module("roadmap.migrations.0126_close_rep02_rd4_note_pul01_2026_12_09")


class _Apps126:
    @staticmethod
    def get_model(_app: str, name: str) -> object:
        return {"RoadmapItem": RoadmapItem, "RoadmapDecision": RoadmapDecision}[name]


def _line126(text: str) -> str:
    return f"{_sync126.STAMP} {text}"


def _rd4(**over: object) -> RoadmapDecision:
    fields: dict[str, object] = {
        "src": "",
        "title": "قرارٌ اختباريّ",
        "status": "open",
        "recommendation": "قديمة",
    }
    fields.update(over)
    return RoadmapDecision.objects.create(code="RD4", **fields)


def test_0126_closes_rep02_once_keeping_end_date_and_adding_1631() -> None:
    from datetime import date

    _item112("REP-02", status="doing", progress=60, end_date=date(2026, 9, 27), pr="#1580")
    assert _sync126.close_rep02(RoadmapItem) == ["REP-02"]
    item = RoadmapItem.objects.get(code="REP-02")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 9, 27))
    assert item.pr == "#1580 #1631"
    assert item.note == f"قديمة\n{_line126(_sync126.REP02_TEXT)}"
    assert _sync126.close_rep02(RoadmapItem) == []


def test_0126_rep02_without_end_date_gets_the_close_date() -> None:
    from datetime import date

    _item112("REP-02", status="doing", progress=60, end_date=None, pr="")
    assert _sync126.close_rep02(RoadmapItem) == ["REP-02"]
    item = RoadmapItem.objects.get(code="REP-02")
    assert item.end_date == date(2026, 12, 9)
    assert item.pr == "#1631"


def test_0126_rep02_done_is_left_untouched() -> None:
    from datetime import date

    _item112("REP-02", status="done", progress=100, end_date=date(2026, 9, 27), pr="#1580")
    assert _sync126.close_rep02(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-02")
    assert (item.status, item.progress, item.pr, item.note) == ("done", 100, "#1580", "قديمة")


def test_0126_rd4_open_becomes_decided_once_with_its_recommendation() -> None:
    from datetime import date

    _rd4()
    assert _sync126.decide_rd4(RoadmapDecision) == ["RD4"]
    assert _sync126.decide_rd4(RoadmapDecision) == []
    decision = RoadmapDecision.objects.get(code="RD4")
    assert (decision.status, decision.decision_date) == ("decided", date(2026, 12, 9))
    assert decision.recommendation == f"قديمة\n{_line126(_sync126.RD4_TEXT)}"
    assert decision.recommendation.count(_line126(_sync126.RD4_TEXT)) == 1
    assert (decision.title, decision.src, decision.decider) == ("قرارٌ اختباريّ", "", "")


def test_0126_rd4_decided_is_left_untouched() -> None:
    from datetime import date

    _rd4(status="decided", decision_date=date(2026, 11, 1))
    assert _sync126.decide_rd4(RoadmapDecision) == []
    decision = RoadmapDecision.objects.get(code="RD4")
    assert (decision.status, decision.decision_date, decision.recommendation) == (
        "decided",
        date(2026, 11, 1),
        "قديمة",
    )


def test_0126_pul01_todo_becomes_doing_with_the_pr_and_note_once() -> None:
    _item112("PUL-01", status="todo", progress=0, pr="")
    assert _sync126.note_pul01(RoadmapItem) == ["PUL-01"]
    assert _sync126.note_pul01(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="PUL-01")
    assert (item.status, item.progress) == ("doing", 0)
    assert item.pr == "#1633"
    assert item.note == f"قديمة\n{_line126(_sync126.PUL01_TEXT)}"
    assert item.note.count(_line126(_sync126.PUL01_TEXT)) == 1


def test_0126_pul01_doing_keeps_status_progress_and_appends_the_pr() -> None:
    _item112("PUL-01", status="doing", progress=40, pr="#1580")
    assert _sync126.note_pul01(RoadmapItem) == ["PUL-01"]
    item = RoadmapItem.objects.get(code="PUL-01")
    assert (item.status, item.progress, item.pr) == ("doing", 40, "#1580 #1633")


def test_0126_pul01_done_is_left_untouched() -> None:
    _item112("PUL-01", status="done", progress=100, pr="#1580")
    assert _sync126.note_pul01(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="PUL-01")
    assert (item.status, item.progress, item.pr, item.note) == ("done", 100, "#1580", "قديمة")


def test_0126_runs_twice_without_repeating_any_line_or_pr() -> None:
    from datetime import date

    _item112("REP-02", status="doing", progress=60, end_date=date(2026, 9, 27), pr="#1580")
    _item112("PUL-01", status="todo", progress=0, pr="")
    _rd4()
    _sync126.forwards(_Apps126, None)
    _sync126.forwards(_Apps126, None)
    assert _sync126.close_rep02(RoadmapItem) == []
    assert _sync126.decide_rd4(RoadmapDecision) == []
    assert _sync126.note_pul01(RoadmapItem) == []
    rep02 = RoadmapItem.objects.get(code="REP-02")
    assert rep02.note.count(_line126(_sync126.REP02_TEXT)) == 1
    assert rep02.pr == "#1580 #1631"
    pul01 = RoadmapItem.objects.get(code="PUL-01")
    assert pul01.note.count(_line126(_sync126.PUL01_TEXT)) == 1
    assert pul01.pr == "#1633"
    rd4 = RoadmapDecision.objects.get(code="RD4")
    assert rd4.recommendation.count(_line126(_sync126.RD4_TEXT)) == 1


def test_0126_changes_only_the_fields_it_owns() -> None:
    from datetime import date

    _item112("REP-02", status="doing", progress=60, end_date=date(2026, 9, 27), pr="#1580")
    _item112("PUL-01", status="todo", progress=0, pr="")
    _rd4()
    _sync126.forwards(_Apps126, None)
    for code in ("REP-02", "PUL-01"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.title, item.criterion, item.lane, item.gate) == (
            "بندٌ اختباريّ",
            "معيارٌ اختباريّ",
            "ops",
            "owner",
        ), code
        assert item.start_date == date(2026, 11, 20), code
    assert RoadmapItem.objects.get(code="REP-02").end_date == date(2026, 9, 27)


def test_0126_missing_items_and_empty_database_are_noops() -> None:
    _sync126.forwards(_Apps126, None)
    assert RoadmapItem.objects.count() == 0
    assert RoadmapDecision.objects.count() == 0
    _item112("PUL-01", status="todo", progress=0, pr="")
    _sync126.forwards(_Apps126, None)
    assert not RoadmapItem.objects.filter(code="REP-02").exists()
    assert not RoadmapDecision.objects.exists()
    assert RoadmapItem.objects.get(code="PUL-01").note == f"قديمة\n{_line126(_sync126.PUL01_TEXT)}"


def test_0126_public_texts_have_no_local_path_host_or_long_hex() -> None:
    import re

    for text in (_sync126.REP02_TEXT, _sync126.RD4_TEXT, _sync126.PUL01_TEXT):
        assert not re.search(r"[A-Za-z]:[\\/]", text)
        assert "/Users/" not in text
        assert not re.search(r"[a-z0-9-]+\.[a-z]{2,}", text, re.IGNORECASE)
        assert not re.search(r"[0-9a-fA-F]{7,}", text)


def test_0126_spec_codes_texts_and_dependency_on_0125() -> None:
    from datetime import date

    assert _sync126.REP02 == "REP-02" and _sync126.REP02_PR == "#1631"
    assert _sync126.RD4 == "RD4"
    assert _sync126.PUL01 == "PUL-01" and _sync126.PUL01_PR == "#1633"
    assert _sync126.STAMP == "[2026-12-09]"
    assert _sync126.CLOSE_DATE == date(2026, 12, 9)
    assert _sync126.REP02_TEXT.startswith("يُغلق بقرار المالك بتنازل عن شرط «ضمن مهلة المنصّة»")
    assert _sync126.REP02_TEXT.endswith("التفصيل في /breach/ لا هنا.")
    assert _sync126.RD4_TEXT.startswith("حُسم بقرار المالك بصفته مسؤول حماية البيانات")
    assert _sync126.RD4_TEXT.endswith("القرار ومبرّره هناك لا هنا.")
    assert _sync126.PUL01_TEXT.startswith("دُمج #1633 ونُشر في 2026-12-08:")
    assert _sync126.PUL01_TEXT.endswith("يبقى التحقّق من بقية المعيار بندًا بندًا قبل الإغلاق.")
    assert _sync126.Migration.dependencies == [("roadmap", "0125_owner_decisions_2026_12_08")]


# ── 0127: إصلاحات جولة الإنتاج (#1642 و#1643) ويوم الاختبار (#1644) — بنودُ N- جديدة (2026-12-12) ──

_sync127 = importlib.import_module("roadmap.migrations.0127_sync_tour_fixes_exam_days_2026_12_12")


class _Apps127:
    @staticmethod
    def get_model(_app: str, name: str) -> object:
        return {"RoadmapItem": RoadmapItem}[name]


def _item127(code: str, **over: object) -> RoadmapItem:
    fields: dict[str, object] = {
        "lane": "ops",
        "title": "بندٌ اختباريّ",
        "status": "todo",
        "progress": 0,
    }
    fields.update(over)
    return RoadmapItem.objects.create(code=code, **fields)


def _snapshot127() -> list[tuple[object, ...]]:
    return list(
        RoadmapItem.objects.order_by("code").values_list(
            "code",
            "status",
            "progress",
            "pr",
            "note",
            "title",
            "criterion",
            "start_date",
            "end_date",
        )
    )


def test_0127_creates_three_items_after_n185_with_listed_fields() -> None:
    from datetime import date

    _item127("N-185")
    assert _sync127.sync(RoadmapItem) == ["N-186", "N-187", "N-188"]
    expected = {
        "N-186": ("#1642", "frontend", date(2026, 12, 11), date(2026, 12, 11), 922),
        "N-187": ("#1643", "frontend", date(2026, 12, 11), date(2026, 12, 11), 923),
        "N-188": ("#1644", "product", date(2026, 12, 11), date(2026, 12, 12), 924),
    }
    for code, (pr, lane, start, end, order) in expected.items():
        item = RoadmapItem.objects.get(code=code)
        assert (item.src, item.lane, item.status, item.progress) == ("N", lane, "done", 100), code
        assert (item.start_date, item.end_date, item.pr) == (start, end, pr), code
        assert (item.date_basis, item.effort, item.deps, item.gate, item.ref) == (
            "من تواريخ الدمج؛ سُجّل 2026-12-12",
            1.0,
            "",
            "",
            "",
        ), code
        assert item.sort_order == order, code
        assert item.note.startswith("[2026-12-12] بند جديد. مدموج ومنشور."), code


def test_0127_n186_taken_moves_the_three_to_187_to_189() -> None:
    _item127("N-185")
    _item127("N-186", status="doing", progress=50, title="بندٌ قائمٌ")
    assert _sync127.sync(RoadmapItem) == ["N-187", "N-188", "N-189"]
    existing = RoadmapItem.objects.get(code="N-186")
    assert (existing.status, existing.progress, existing.title) == ("doing", 50, "بندٌ قائمٌ")
    assert RoadmapItem.objects.get(code="N-187").pr == "#1642"
    assert RoadmapItem.objects.get(code="N-188").pr == "#1643"
    assert RoadmapItem.objects.get(code="N-189").pr == "#1644"


def test_0127_item_already_carrying_a_request_is_skipped_silently() -> None:
    _item127("N-185")
    _item127("WNG-09", pr="#1643 #1700")
    assert _sync127.sync(RoadmapItem) == ["N-186", "N-187"]
    assert RoadmapItem.objects.get(code="N-186").pr == "#1642"
    assert RoadmapItem.objects.get(code="N-187").pr == "#1644"
    assert RoadmapItem.objects.filter(pr__contains="#1643").count() == 1
    assert RoadmapItem.objects.get(code="WNG-09").pr == "#1643 #1700"


def test_0127_longer_number_does_not_count_as_the_same_request() -> None:
    _item127("N-185", pr="#16420")
    assert _sync127.sync(RoadmapItem) == ["N-186", "N-187", "N-188"]
    assert RoadmapItem.objects.get(code="N-185").pr == "#16420"


def test_0127_second_run_changes_nothing() -> None:
    _item127("N-185")
    _sync127.sync(RoadmapItem)
    before = _snapshot127()
    assert _sync127.sync(RoadmapItem) == []
    _sync127.forwards(_Apps127, None)
    assert _snapshot127() == before


def test_0127_existing_items_are_left_untouched() -> None:
    from datetime import date

    _item127(
        "N-185",
        lane="product",
        title="عنوانٌ من المطوّر",
        status="doing",
        progress=30,
        pr="#1600",
        note="ملاحظةٌ قديمة",
        criterion="معيارٌ قديم",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 5),
    )
    _sync127.forwards(_Apps127, None)
    item = RoadmapItem.objects.get(code="N-185")
    assert (item.lane, item.title, item.status, item.progress) == (
        "product",
        "عنوانٌ من المطوّر",
        "doing",
        30,
    )
    assert (item.pr, item.note, item.criterion) == ("#1600", "ملاحظةٌ قديمة", "معيارٌ قديم")
    assert (item.start_date, item.end_date) == (date(2026, 12, 1), date(2026, 12, 5))


def test_0127_empty_base_is_a_noop_through_forwards() -> None:
    _sync127.forwards(_Apps127, None)
    assert RoadmapItem.objects.count() == 0
    _item127("N-185")
    _sync127.forwards(_Apps127, None)
    assert RoadmapItem.objects.filter(pr__contains="#1642").count() == 1


def test_0127_public_texts_have_no_local_path_host_or_long_hex() -> None:
    import re

    for spec in _sync127.ITEMS:
        for text in (spec["title"], spec["criterion"], spec["note"]):
            assert not re.search(r"[A-Za-z]:[\\/]", text)
            assert "/Users/" not in text
            assert not re.search(r"[a-z0-9-]+\.[a-z]{2,}", text, re.IGNORECASE)
            assert not re.search(r"[0-9a-fA-F]{7,}", text)


def test_0127_spec_texts_codes_and_dependency_on_0126() -> None:
    assert _sync127.STAMP == "[2026-12-12]"
    assert _sync127.FIRST_N == 186
    assert [spec["pr"] for spec in _sync127.ITEMS] == ["#1642", "#1643", "#1644"]
    assert [spec["sort_order"] for spec in _sync127.ITEMS] == [922, 923, 924]
    assert _sync127.ITEMS[0]["title"] == (
        "إصلاحات تنقّل من جولة الإنتاج: رابط الجدولة الذكية، و«التقييمات والدرجات»، وسنة التحليلات"
    )
    assert _sync127.ITEMS[1]["title"] == (
        "قائمة الشؤون الأكاديمية: إخفاء روابط الصفحات الست «قيد التطوير» حتى تُبنى"
    )
    assert _sync127.ITEMS[2]["title"] == (
        "لوحة المدير تعرف أيام الاختبارات فتقول «يوم اختبارات» بدل تنبيه «غير مرصود»"
    )
    assert _sync127.ITEMS[1]["criterion"] == (
        "لا رابط في القائمة إلى صفحة «قيد التطوير»، والمسارات والعروض باقية."
    )
    assert _sync127.ITEMS[2]["note"].endswith("يحتاج دورة في كنترول الاختبارات.")
    assert _sync127.Migration.dependencies == [
        ("roadmap", "0126_close_rep02_rd4_note_pul01_2026_12_09")
    ]


# ── 0128: صفحة «بحث بالمسمى الوظيفي» (#1640 و#1641) — بندُ N- جديد (2026-12-12) ──

_sync128 = importlib.import_module("roadmap.migrations.0128_sync_job_title_search_2026_12_12")


class _Apps128:
    @staticmethod
    def get_model(_app: str, name: str) -> object:
        return {"RoadmapItem": RoadmapItem}[name]


def _item128(code: str, **over: object) -> RoadmapItem:
    fields: dict[str, object] = {
        "lane": "ops",
        "title": "بندٌ اختباريّ",
        "status": "todo",
        "progress": 0,
    }
    fields.update(over)
    return RoadmapItem.objects.create(code=code, **fields)


def _snapshot128() -> list[tuple[object, ...]]:
    return list(
        RoadmapItem.objects.order_by("code").values_list(
            "code",
            "status",
            "progress",
            "pr",
            "note",
            "title",
            "criterion",
            "start_date",
            "end_date",
        )
    )


def _fill128(upto: int) -> None:
    """يُنشئ بنودًا قائمةً من N-186 حتى N-upto، فتكون الرموز مشغولةً."""
    for n in range(186, upto + 1):
        _item128(f"N-{n}")


def test_0128_creates_one_item_after_n188_with_listed_fields() -> None:
    from datetime import date

    _fill128(188)
    assert _sync128.sync(RoadmapItem) == ["N-189"]
    item = RoadmapItem.objects.get(code="N-189")
    assert (item.src, item.lane, item.status, item.progress) == ("N", "product", "done", 100)
    assert (item.start_date, item.end_date) == (date(2026, 12, 11), date(2026, 12, 11))
    assert item.pr == "#1640 #1641"
    assert (item.date_basis, item.effort, item.deps, item.gate, item.ref) == (
        "من تواريخ الدمج؛ سُجّل 2026-12-12",
        1.0,
        "",
        "",
        "",
    )
    assert item.sort_order == 925
    assert item.title == (
        "صفحة «بحث بالمسمى الوظيفي» في قسم الخطط: ما يخصّ المسمى من الإجراءات والموظفين واللجان"
    )
    assert item.criterion == _sync128.ITEM["criterion"]
    assert item.note.startswith("[2026-12-12] بند جديد. مدموج ومنشور.")


def test_0128_taken_next_code_moves_to_the_first_free_one() -> None:
    _fill128(189)
    assert _sync128.sync(RoadmapItem) == ["N-190"]
    assert RoadmapItem.objects.get(code="N-190").pr == "#1640 #1641"
    assert RoadmapItem.objects.get(code="N-189").pr == ""


@pytest.mark.parametrize("pr", ["#1640", "#1641", "#1700 #1641"])
def test_0128_item_carrying_one_of_the_requests_skips_silently(pr: str) -> None:
    _item128("N-185")
    _item128("WNG-09", pr=pr)
    before = _snapshot128()
    assert _sync128.sync(RoadmapItem) == []
    assert _snapshot128() == before
    assert not RoadmapItem.objects.filter(code="N-186").exists()


def test_0128_longer_number_does_not_count_as_the_same_request() -> None:
    _item128("N-185", pr="#16400 #16410")
    assert _sync128.sync(RoadmapItem) == ["N-186"]
    assert RoadmapItem.objects.get(code="N-186").pr == "#1640 #1641"


def test_0128_second_run_changes_nothing() -> None:
    _item128("N-185")
    _sync128.sync(RoadmapItem)
    before = _snapshot128()
    assert _sync128.sync(RoadmapItem) == []
    _sync128.forwards(_Apps128, None)
    assert _snapshot128() == before


def test_0128_existing_items_are_left_untouched() -> None:
    from datetime import date

    _item128(
        "N-185",
        lane="product",
        title="عنوانٌ من المطوّر",
        status="doing",
        progress=30,
        pr="#1600",
        note="ملاحظةٌ قديمة",
        criterion="معيارٌ قديم",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 5),
    )
    _sync128.forwards(_Apps128, None)
    item = RoadmapItem.objects.get(code="N-185")
    assert (item.lane, item.title, item.status, item.progress) == (
        "product",
        "عنوانٌ من المطوّر",
        "doing",
        30,
    )
    assert (item.pr, item.note, item.criterion) == ("#1600", "ملاحظةٌ قديمة", "معيارٌ قديم")
    assert (item.start_date, item.end_date) == (date(2026, 12, 1), date(2026, 12, 5))


def test_0128_empty_base_is_a_noop_through_forwards() -> None:
    _sync128.forwards(_Apps128, None)
    assert RoadmapItem.objects.count() == 0
    _item128("N-185")
    _sync128.forwards(_Apps128, None)
    assert RoadmapItem.objects.filter(pr__contains="#1640").count() == 1


def test_0128_public_texts_have_no_local_path_host_or_long_hex() -> None:
    import re

    for text in (
        _sync128.ITEM["title"],
        _sync128.ITEM["criterion"],
        _sync128.ITEM["note"],
    ):
        assert not re.search(r"[A-Za-z]:[\\/]", text)
        assert "/Users/" not in text
        assert not re.search(r"[a-z0-9-]+\.[a-z]{2,}", text, re.IGNORECASE)
        assert not re.search(r"[0-9a-fA-F]{7,}", text)


def test_0128_spec_codes_texts_and_dependency_on_0127() -> None:
    assert _sync128.STAMP == "[2026-12-12]"
    assert _sync128.FIRST_N == 186
    assert _sync128.PRS == ("#1640", "#1641")
    assert _sync128.ITEM["sort_order"] == 925
    assert _sync128.ITEM["criterion"] == (
        "المدير والنائبان، كلٌّ بحسب قسمه، يختارون مسمًّى أو يكتبون جزءًا منه، فتظهر إجراءات الخطط "
        "المدرسية بحالة كل أشهرها وتأخّرها، وإجراءات الخطة التشغيلية، والموظفون واللجان بهذا المسمى، "
        "بإملاء موحَّد."
    )
    assert _sync128.Migration.dependencies == [
        ("roadmap", "0127_sync_tour_fixes_exam_days_2026_12_12")
    ]


# ── 0129: إغلاق REP-09 بقرار المالك بعد التقليم الأسبوعي (2026-12-13) ──

_sync129 = importlib.import_module("roadmap.migrations.0129_close_rep09_2026_12_13")


def _line129(text: str) -> str:
    return f"{_sync129.STAMP} {text}"


def test_0129_closes_rep09_once_with_the_end_date_and_the_pr() -> None:
    from datetime import date

    _item112("REP-09", status="doing", progress=40, end_date=None, pr="#1580")
    assert _sync129.close_rep09(RoadmapItem) == ["REP-09"]
    item = RoadmapItem.objects.get(code="REP-09")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 13))
    assert item.note == f"قديمة\n{_line129(_sync129.REP09_TEXT)}"
    assert item.note.count(_line129(_sync129.REP09_TEXT)) == 1
    assert item.pr == "#1580 #1617"


def test_0129_runs_twice_without_repeating_the_note_or_the_pr() -> None:
    _item112("REP-09", status="doing", progress=40, end_date=None, pr="#1580")
    _sync129.forwards(_Apps106, None)
    _sync129.forwards(_Apps106, None)
    assert _sync129.close_rep09(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-09")
    assert item.note.count(_line129(_sync129.REP09_TEXT)) == 1
    assert item.pr.split().count("#1617") == 1
    assert item.pr == "#1580 #1617"


def test_0129_keeps_an_end_date_already_set() -> None:
    from datetime import date

    _item112("REP-09", status="blocked", progress=40, end_date=date(2026, 12, 2), pr="#1580")
    assert _sync129.close_rep09(RoadmapItem) == ["REP-09"]
    item = RoadmapItem.objects.get(code="REP-09")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 2))


def test_0129_done_rep09_is_left_untouched() -> None:
    from datetime import date

    _item112("REP-09", status="done", progress=100, end_date=None, pr="#1580")
    assert _sync129.close_rep09(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="REP-09")
    assert (item.status, item.progress, item.end_date, item.note, item.pr) == (
        "done",
        100,
        None,
        "قديمة",
        "#1580",
    )
    assert item.start_date == date(2026, 11, 20)


def test_0129_pr_that_would_exceed_64_chars_stays_as_it_is() -> None:
    existing = " ".join(f"#{n}" for n in range(1000, 1010))
    assert len(existing) <= 64 and len(f"{existing} #1617") > 64
    _item112("REP-09", status="doing", progress=40, end_date=None, pr=existing)
    assert _sync129.close_rep09(RoadmapItem) == ["REP-09"]
    item = RoadmapItem.objects.get(code="REP-09")
    assert item.pr == existing
    assert item.status == "done"
    assert item.note == f"قديمة\n{_line129(_sync129.REP09_TEXT)}"


def test_0129_leaves_start_gate_criterion_and_title_as_they_are() -> None:
    _item112("REP-09", status="doing", progress=40, end_date=None, pr="#1580")
    _sync129.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="REP-09")
    assert item.start_date.isoformat() == "2026-11-20"
    assert item.gate == "owner"
    assert (item.title, item.criterion) == ("بندٌ اختباريّ", "معيارٌ اختباريّ")


def test_0129_does_not_touch_other_items() -> None:
    _item112("REP-08", status="doing", progress=25, end_date=None, pr="#1580")
    _item112("REP-15", status="doing", progress=40, end_date=None, pr="#1595")
    _sync129.forwards(_Apps106, None)
    for code in ("REP-08", "REP-15"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.note, item.pr) == (
            "doing",
            25 if code == "REP-08" else 40,
            "قديمة",
            "#1580" if code == "REP-08" else "#1595",
        ), code


def test_0129_missing_item_and_empty_database_are_noops() -> None:
    _sync129.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync129.close_rep09(RoadmapItem) == []
    _item112("REP-15", status="doing", progress=40, pr="#1595")
    _sync129.forwards(_Apps106, None)
    assert not RoadmapItem.objects.filter(code="REP-09").exists()


def test_0129_public_text_has_no_local_path_host_or_long_hex() -> None:
    import re

    text = _sync129.REP09_TEXT
    assert not re.search(r"[A-Za-z]:[\\/]", text)
    assert "/Users/" not in text
    assert not re.search(r"[a-z0-9-]+\.[a-z]{2,}", text, re.IGNORECASE)
    assert not re.search(r"[0-9a-fA-F]{7,}", text)


def test_0129_spec_code_pr_texts_and_dependency_on_0128() -> None:
    assert _sync129.REP09 == "REP-09"
    assert _sync129.REP09_PR == "#1617"
    assert _sync129.STAMP == "[2026-12-13]"
    assert _sync129.REP09_TEXT.startswith("يُغلق بقرار المالك (2026-12-06) بعد التقليم الأسبوعي")
    assert _sync129.REP09_TEXT.endswith(
        "ولا حاوية اليوم لأي شجرة مُزالة، وفروعها كلها محفوظة في حزم."
    )
    assert _sync129.Migration.dependencies == [("roadmap", "0128_sync_job_title_search_2026_12_12")]


# ── 0130: تقدّم U-12 بعد نشر البطاقة 1 من 3 دون إغلاق (2026-12-14) ──

_sync130 = importlib.import_module("roadmap.migrations.0130_sync_u12_card1_2026_12_14")


def _line130(text: str) -> str:
    return f"{_sync130.STAMP} {text}"


def test_0130_moves_u12_to_doing_once_with_progress_start_and_pr() -> None:
    from datetime import date

    _item112("U-12", status="todo", progress=0, start_date=None, pr="")
    assert _sync130.sync_u12(RoadmapItem) == ["U-12"]
    item = RoadmapItem.objects.get(code="U-12")
    assert (item.status, item.progress, item.start_date) == ("doing", 33, date(2026, 12, 14))
    assert item.note == f"قديمة\n{_line130(_sync130.U12_TEXT)}"
    assert item.note.count(_line130(_sync130.U12_TEXT)) == 1
    assert item.pr == "#1649"
    assert item.end_date == date(2026, 12, 2)


def test_0130_runs_twice_without_repeating_the_note_or_the_pr() -> None:
    _item112("U-12", status="todo", progress=0, start_date=None, pr="")
    _sync130.forwards(_Apps106, None)
    _sync130.forwards(_Apps106, None)
    assert _sync130.sync_u12(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="U-12")
    assert item.note.count(_line130(_sync130.U12_TEXT)) == 1
    assert item.pr.split().count("#1649") == 1
    assert item.pr == "#1649"


def test_0130_done_u12_is_left_untouched() -> None:
    from datetime import date

    _item112("U-12", status="done", progress=100, start_date=None, pr="#1500")
    assert _sync130.sync_u12(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="U-12")
    assert (item.status, item.progress, item.start_date, item.note, item.pr) == (
        "done",
        100,
        None,
        "قديمة",
        "#1500",
    )
    assert item.end_date == date(2026, 12, 2)


def test_0130_keeps_an_existing_start_and_a_progress_above_33() -> None:
    from datetime import date

    _item112("U-12", status="todo", progress=50, pr="#1600")
    assert _sync130.sync_u12(RoadmapItem) == ["U-12"]
    item = RoadmapItem.objects.get(code="U-12")
    assert (item.status, item.progress) == ("doing", 50)
    assert item.start_date == date(2026, 11, 20)
    assert item.pr == "#1600 #1649"


def test_0130_pr_that_would_exceed_64_chars_stays_as_it_is_and_rest_applies() -> None:
    existing = " ".join(f"#{n}" for n in range(1000, 1010))
    assert len(existing) <= 64 and len(f"{existing} #1649") > 64
    _item112("U-12", status="todo", progress=0, start_date=None, pr=existing)
    assert _sync130.sync_u12(RoadmapItem) == ["U-12"]
    item = RoadmapItem.objects.get(code="U-12")
    assert item.pr == existing
    assert (item.status, item.progress) == ("doing", 33)
    assert item.note == f"قديمة\n{_line130(_sync130.U12_TEXT)}"


def test_0130_leaves_end_gate_criterion_title_and_lane_as_they_are() -> None:
    from datetime import date

    _item112("U-12", status="todo", progress=0, start_date=None, pr="")
    _sync130.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="U-12")
    assert item.end_date == date(2026, 12, 2)
    assert item.gate == "owner"
    assert (item.title, item.criterion, item.lane) == ("بندٌ اختباريّ", "معيارٌ اختباريّ", "ops")


def test_0130_does_not_touch_other_items() -> None:
    _item112("U-11", status="doing", progress=40, start_date=None, pr="#1580")
    _item112("U-13", status="todo", progress=0, start_date=None, pr="")
    _sync130.forwards(_Apps106, None)
    for code in ("U-11", "U-13"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.start_date, item.note, item.pr) == (
            ("doing", 40, None, "قديمة", "#1580")
            if code == "U-11"
            else ("todo", 0, None, "قديمة", "")
        ), code


def test_0130_missing_item_and_empty_database_are_noops() -> None:
    _sync130.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync130.sync_u12(RoadmapItem) == []
    _item112("U-11", status="doing", progress=40, pr="#1580")
    _sync130.forwards(_Apps106, None)
    assert not RoadmapItem.objects.filter(code="U-12").exists()


def test_0130_public_text_has_no_local_path_host_or_long_hex() -> None:
    import re

    text = _sync130.U12_TEXT
    assert not re.search(r"[A-Za-z]:[\\/]", text)
    assert "/Users/" not in text
    assert not re.search(r"[a-z0-9-]+\.[a-z]{2,}", text, re.IGNORECASE)
    assert not re.search(r"[0-9a-fA-F]{7,}", text)


def test_0130_spec_code_pr_texts_and_dependency_on_0129() -> None:
    assert _sync130.U12 == "U-12"
    assert _sync130.U12_PR == "#1649"
    assert _sync130.STAMP == "[2026-12-14]"
    assert _sync130.U12_TEXT.startswith("البطاقة 1 من 3 دُمجت (#1649) ونُشرت في 2026-12-14:")
    assert _sync130.U12_TEXT.endswith("خارج المستودع.")
    assert _sync130.Migration.dependencies == [("roadmap", "0129_close_rep09_2026_12_13")]


# ── 0131: حذف سطر «لم يبدأ» القديم من ملاحظة U-12 (2026-12-14) ──

_sync131 = importlib.import_module("roadmap.migrations.0131_u12_note_cleanup_2026_12_14")


def _item131(note: str, **over: object) -> RoadmapItem:
    from datetime import date

    fields: dict[str, object] = {
        "status": "doing",
        "progress": 33,
        "start_date": date(2026, 12, 14),
        "end_date": date(2026, 12, 2),
        "gate": "owner",
        "note": note,
        "title": "بندٌ اختباريّ",
        "criterion": "معيارٌ اختباريّ",
        "pr": "#1649",
    }
    fields.update(over)
    return RoadmapItem.objects.create(code="U-12", lane="ops", **fields)


def test_0131_removes_the_stale_line_and_keeps_the_rest() -> None:
    from datetime import date

    _item131("لم يبدأ\n[2026-12-14] نص")
    assert _sync131.clean_u12(RoadmapItem) == ["U-12"]
    item = RoadmapItem.objects.get(code="U-12")
    assert item.note == "[2026-12-14] نص"
    assert (item.status, item.progress, item.start_date, item.end_date, item.pr) == (
        "doing",
        33,
        date(2026, 12, 14),
        date(2026, 12, 2),
        "#1649",
    )


def test_0131_runs_twice_without_changing_the_note() -> None:
    _item131("لم يبدأ\n[2026-12-14] نص")
    _sync131.forwards(_Apps106, None)
    _sync131.forwards(_Apps106, None)
    assert _sync131.clean_u12(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="U-12").note == "[2026-12-14] نص"


def test_0131_note_without_the_stale_line_is_not_saved() -> None:
    item = _item131("قديمة")
    before = RoadmapItem.objects.get(code="U-12").updated_at
    assert _sync131.clean_u12(RoadmapItem) == []
    after = RoadmapItem.objects.get(code="U-12")
    assert after.note == "قديمة"
    assert after.updated_at == before
    assert item.pk == after.pk


def test_0131_phrase_inside_a_longer_line_stays() -> None:
    _item131("العمل لم يبدأ بعد\n[2026-12-14] نص")
    assert _sync131.clean_u12(RoadmapItem) == []
    assert RoadmapItem.objects.get(code="U-12").note == "العمل لم يبدأ بعد\n[2026-12-14] نص"


def test_0131_keeps_crlf_endings_of_the_remaining_lines() -> None:
    _item131("لم يبدأ\r\nسطر أول\r\nسطر ثانٍ")
    assert _sync131.clean_u12(RoadmapItem) == ["U-12"]
    assert RoadmapItem.objects.get(code="U-12").note == "سطر أول\r\nسطر ثانٍ"


def test_0131_note_that_is_only_the_phrase_becomes_empty() -> None:
    _item131("لم يبدأ")
    assert _sync131.clean_u12(RoadmapItem) == ["U-12"]
    assert RoadmapItem.objects.get(code="U-12").note == ""


def test_0131_does_not_touch_other_items_or_an_empty_database() -> None:
    _sync131.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    _item131("لم يبدأ")
    RoadmapItem.objects.filter(code="U-12").update(code="U-11")
    _item131("قديمة")
    _sync131.forwards(_Apps106, None)
    assert RoadmapItem.objects.get(code="U-11").note == "لم يبدأ"
    assert RoadmapItem.objects.get(code="U-12").note == "قديمة"


def test_0131_spec_stale_line_and_dependency_on_0130() -> None:
    assert _sync131.U12 == "U-12"
    assert _sync131.STALE_LINE == "لم يبدأ"
    assert _sync131.Migration.dependencies == [("roadmap", "0130_sync_u12_card1_2026_12_14")]


# ── 0132: إغلاق U-12 بعد نشر البطاقات الخمس (2026-12-16) ──

_sync132 = importlib.import_module("roadmap.migrations.0132_close_u12_2026_12_16")


def _line132(text: str) -> str:
    return f"{_sync132.STAMP} {text}"


def test_0132_closes_u12_once_with_progress_pr_and_note() -> None:
    from datetime import date

    _item112("U-12", status="doing", progress=33, end_date=None, pr="#1649")
    assert _sync132.close_u12(RoadmapItem) == ["U-12"]
    item = RoadmapItem.objects.get(code="U-12")
    assert (item.status, item.progress, item.end_date) == ("done", 100, date(2026, 12, 16))
    assert item.start_date == date(2026, 11, 20)
    assert item.note == f"قديمة\n{_line132(_sync132.U12_TEXT)}"
    assert item.note.count(_line132(_sync132.U12_TEXT)) == 1
    assert item.pr == "#1649 #1664 #1665 #1666 #1667"


def test_0132_runs_twice_without_repeating_the_note_or_the_pr() -> None:
    _item112("U-12", status="doing", progress=33, pr="#1649")
    _sync132.forwards(_Apps106, None)
    _sync132.forwards(_Apps106, None)
    assert _sync132.close_u12(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="U-12")
    assert item.note.count(_line132(_sync132.U12_TEXT)) == 1
    assert item.pr.split().count("#1664") == 1
    assert item.pr == "#1649 #1664 #1665 #1666 #1667"


def test_0132_done_u12_is_left_untouched() -> None:
    from datetime import date

    _item112("U-12", status="done", progress=100, pr="#1500")
    assert _sync132.close_u12(RoadmapItem) == []
    item = RoadmapItem.objects.get(code="U-12")
    assert (item.status, item.progress, item.note, item.pr) == (
        "done",
        100,
        "قديمة",
        "#1500",
    )
    assert item.end_date == date(2026, 12, 2)


def test_0132_keeps_an_end_date_already_set_even_if_past() -> None:
    from datetime import date

    _item112("U-12", status="doing", progress=33, end_date=date(2026, 12, 2), pr="#1649")
    assert _sync132.close_u12(RoadmapItem) == ["U-12"]
    item = RoadmapItem.objects.get(code="U-12")
    assert item.end_date == date(2026, 12, 2)
    assert item.start_date == date(2026, 11, 20)


def test_0132_empty_end_date_becomes_the_closing_date_and_start_is_kept() -> None:
    from datetime import date

    _item112("U-12", status="doing", progress=33, start_date=None, end_date=None, pr="#1649")
    assert _sync132.close_u12(RoadmapItem) == ["U-12"]
    item = RoadmapItem.objects.get(code="U-12")
    assert item.end_date == date(2026, 12, 16)
    assert item.start_date is None


def test_0132_pr_that_would_exceed_64_chars_stays_as_it_is_and_still_closes() -> None:
    existing = " ".join(f"#{n}" for n in range(1000, 1010))
    assert len(existing) <= 64 and len(f"{existing} #1664 #1665 #1666 #1667") > 64
    _item112("U-12", status="doing", progress=33, end_date=None, pr=existing)
    assert _sync132.close_u12(RoadmapItem) == ["U-12"]
    item = RoadmapItem.objects.get(code="U-12")
    assert item.pr == existing
    assert item.status == "done"
    assert item.note == f"قديمة\n{_line132(_sync132.U12_TEXT)}"


def test_0132_keeps_earlier_note_lines_before_the_new_one() -> None:
    _item112("U-12", status="doing", progress=33, pr="#1649", note="سطر أول\nسطر ثانٍ")
    assert _sync132.close_u12(RoadmapItem) == ["U-12"]
    item = RoadmapItem.objects.get(code="U-12")
    assert item.note == f"سطر أول\nسطر ثانٍ\n{_line132(_sync132.U12_TEXT)}"


def test_0132_leaves_gate_criterion_title_and_lane_as_they_are() -> None:
    _item112("U-12", status="doing", progress=33, pr="#1649")
    _sync132.forwards(_Apps106, None)
    item = RoadmapItem.objects.get(code="U-12")
    assert item.gate == "owner"
    assert (item.title, item.criterion, item.lane) == ("بندٌ اختباريّ", "معيارٌ اختباريّ", "ops")


def test_0132_does_not_touch_other_items() -> None:
    _item112("U-11", status="doing", progress=40, pr="#1580")
    _item112("U-13", status="todo", progress=0, start_date=None, end_date=None, pr="")
    _sync132.forwards(_Apps106, None)
    for code in ("U-11", "U-13"):
        item = RoadmapItem.objects.get(code=code)
        assert (item.status, item.progress, item.note, item.pr) == (
            ("doing", 40, "قديمة", "#1580") if code == "U-11" else ("todo", 0, "قديمة", "")
        ), code


def test_0132_missing_item_and_empty_database_are_noops() -> None:
    _sync132.forwards(_Apps106, None)
    assert RoadmapItem.objects.count() == 0
    assert _sync132.close_u12(RoadmapItem) == []
    _item112("U-11", status="doing", progress=40, pr="#1580")
    _sync132.forwards(_Apps106, None)
    assert not RoadmapItem.objects.filter(code="U-12").exists()
    assert RoadmapItem.objects.get(code="U-11").status == "doing"


def test_0132_public_text_has_no_local_path_host_or_long_hex() -> None:
    import re

    text = _sync132.U12_TEXT
    assert not re.search(r"[A-Za-z]:[\\/]", text)
    assert "/Users/" not in text
    assert not re.search(r"[a-z0-9-]+\.[a-z]{2,}", text, re.IGNORECASE)
    assert not re.search(r"[0-9a-fA-F]{7,}", text)


def test_0132_spec_code_pr_texts_and_dependency_on_0131() -> None:
    assert _sync132.U12 == "U-12"
    assert _sync132.U12_PRS == "#1664 #1665 #1666 #1667"
    assert _sync132.STAMP == "[2026-12-16]"
    assert _sync132.U12_TEXT.startswith("يُغلق بأمر المالك (2026-12-16) بعد نشر البطاقات الخمس:")
    assert _sync132.U12_TEXT.endswith("وقائمتها موثّقة خارج المستودع (2026-12-16).")
    assert _sync132.Migration.dependencies == [("roadmap", "0131_u12_note_cleanup_2026_12_14")]
