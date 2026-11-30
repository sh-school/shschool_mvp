"""حارسُ عقد التصدير المركزيّ (W-20261109-013): كلُّ `export_button` إمّا نوعٌ مسجَّلٌ في السجلّ المركزيّ أو مستثنًى بسببٍ مكتوب.

المفتاحُ: اسمُ المسار حين يُمرَّر (`"student_affairs:student_list_xlsx"`)، وإلّا `قالب::href|form` للزرّ بلا اسم مسار
(`href="?export=pdf"` أو زرِّ إرسالٍ في نموذج). وبطاقةُ الترحيل تنقل مفتاحَها من `EXEMPT` إلى `REGISTERED` — فلا يعود الاستثناءُ
يتّسع بصمت: زرٌّ جديدٌ بلا نوعٍ ولا سببٍ يُرفض، واستثناءٌ لم يعد لازماً يُرفض كذلك.
"""

import pathlib
import re

from core.exports import contract, registry

ROOT = pathlib.Path(__file__).resolve().parent.parent
_BUTTON = re.compile(r'\{% export_button "(?:xlsx|pdf)"(?:\s+"([^"]+)")?')

#: اسمُ المسار ← نوعُه في السجلّ المركزيّ (`core.exports.registry`) وعقدِ الجداول (`core.exports.contract`).
REGISTERED = {
    "student_affairs:student_list_xlsx": "student_affairs.student_list_xlsx",
    # W-20261109-006: الحضورُ والسلوكُ والتأخّرُ والأنشطةُ والتحرّكاتُ والتقريرُ اليوميّ والإحصاءُ وملفُّ الطالب.
    "student_affairs:attendance_export": "student_affairs.attendance_xlsx",
    "student_affairs:behavior_export": "student_affairs.behavior_xlsx",
    "student_affairs:tardiness_export": "student_affairs.tardiness_xlsx",
    "student_affairs:activities_export": "student_affairs.activities_xlsx",
    "student_affairs:enrolment_movements_export": "student_affairs.movements_xlsx",
    "behavior:daily_report_xlsx": "behavior.daily_xlsx",
    "templates/behavior/statistics.html::href": "behavior.statistics_xlsx",
    "behavior:student_profile_xlsx": "behavior.student_profile_xlsx",
    # W-20261109-007: سجلُّ الجناح وتقريرُ الوزارة وأذوناتُ الخروج والتقارير الأكاديميّةُ الأربعةُ وكشفُ الدرجات ونتائجُ الصفّ.
    "wings:register_xlsx": "wings.register_xlsx",
    "wings:ministry_xlsx": "wings.ministry_table_xlsx",
    "wings:exit_permits_xlsx": "wings.exit_permits_xlsx",
    # أربعةُ تقارير بمسارٍ واحدٍ (`report` = quiz | exam-results | progress | monthly): `academic.<…>_xlsx` لكلٍّ منها.
    "academic_management:report_xlsx": "academic.quiz_xlsx",
    "export_gradebook": "assessments.gradebook_xlsx",
    "class_results_excel": "reports.class_results_xlsx",
    # W-20261110-004: حضورُ الموظفين (تقريرُ الشهر وكشفُ اليوم) ومتابعةُ الغياب (التواصلُ والإجراءات بمسارٍ واحدٍ بحسب `page`).
    "staff_affairs:attendance_report_xlsx": "staff_affairs.attendance_month_table",
    "staff_affairs:attendance_daily_xlsx": "staff_affairs.attendance_day_table",
    "absence_followup_xlsx": "operations.absence_contact_xlsx",
    # W-20261111-006: سجلُّ زيارات العيادة المعروض بفلتر من/إلى.
    "clinic:visits_export_xlsx": "clinic.visits_xlsx",
}

_LATER = (
    "ترحيلٌ مؤجَّل: صفحةُ جدولٍ تُرحَّل إلى عقد core/exports في بطاقةٍ لاحقة "
    "(W-20261109-013 تبني العقدَ ونوعاً تجريبيّاً واحداً فقط)"
)
_SAME_TABLE = "PDF للجدول المسجَّل نفسِه: يبنيه `build_table_pdf` من `table_rows` بمحدِّد الجدول، فنوعُه ثانويٌّ لا جدولٌ مستقلّ"
_DOCUMENT = (
    "وثيقةٌ مفردةٌ لطالبٍ أو واقعة (كشفٌ/إنذارٌ/تعهّدٌ/استمارة) لا جدولٌ بصفوفٍ ومرشِّحات، فلا محدِّدَ قائمةٍ لها"
)
_SAME_SELECTOR = (
    "PDF ورقةِ طباعةٍ (إطارٌ واتّجاهٌ وعناوينُ أجنحة) تقرأ صفوفَها من محدِّد الجدول المسجَّل نفسِه `shown_rows` — "
    "المعروضُ هو المُصدَّر، وقالبُها خاصٌّ بالورقة فلا يمرّ بـ`build_table_pdf`"
)
_REPORT = (
    "تقريرٌ مجمَّعٌ بالسنة (مؤشّراتٌ وخطّةٌ تشغيليّة) لا جدولٌ بصفوفٍ ومرشِّحاتٍ: الصفحةُ والملفُّ يقرآن الخدمةَ نفسَها "
    "(`get_progress_report_data` / `KPIService.compute`) بقدرةٍ مدرسيّةٍ واحدةٍ لا يتبدّل بها المعروضُ بين الأدوار"
)
_SCHEDULE = "الجدولُ المعتمد خطٌّ أحمرُ لا يُمسّ (D-381م): تصديرُه خارج ترحيل العقد المركزيّ بقرار المالك"
_BLANK = "قالبٌ فارغٌ للاستيراد (ترويسةُ أعمدةٍ بلا صفوف) لا تصديرُ بياناتٍ معروضة"
_MONTHLY = (
    "W-20261130-006: تقريرٌ شهريٌّ مجمَّعٌ بعدّاتٍ (لا جدولَ صفوفٍ ولا مرشِّحاتٍ معروضة)؛ يبنيه باني clinic.monthly_xlsx / "
    "clinic.monthly_pdf المسجَّل في السجلّ المركزيّ بقدرة clinic.export، والعرضُ يستدعيه بلا منطق تصديرٍ ثانٍ"
)

EXEMPT: dict[str, str] = {
    **dict.fromkeys(
        (
            "student_export_excel",
            "behavior_excel",
            "attendance_excel",
        ),
        _LATER,
    ),
    **dict.fromkeys(
        ("absence_followup_pdf", "templates/operations/absence_followup/viewer.html::href"),
        _SAME_SELECTOR,
    ),
    **dict.fromkeys(("quality_report_pdf", "kpi_monthly_pdf"), _REPORT),
    **dict.fromkeys(
        ("schedule_export_excel", "schedule_export_pdf", "schedule_pages_pdf"), _SCHEDULE
    ),
    **dict.fromkeys(
        (
            "student_affairs:student_list_pdf",
            "student_affairs:attendance_pdf",
            "student_affairs:behavior_pdf",
            "student_affairs:tardiness_pdf",
            "behavior:daily_report_pdf",
            "wings:register_pdf",
            "wings:ministry_pdf",
            "wings:exit_permits_pdf",
            "academic_management:report_pdf",
            "export_gradebook_pdf",
            "clinic:visits_export_pdf",
        ),
        _SAME_TABLE,
    ),
    **dict.fromkeys(
        (
            "wings:exit_permit_pdf",
            "student_result_pdf",
            "student_affairs:student_profile_pdf",
            "observation_pdf_view",
            "observation_pdf",
            "supervisor_followup_pdf",  # نموذج 19: استمارةُ متابعةٍ واحدة
            "breach:pdf",
            "behavior:warning_pdf",
            "behavior:student_pdf",
            "behavior:student_behavior_pdf",
            "behavior:policy_pdf",
            "behavior:parent_pdf",
            # شهاداتُ الصفّ: شهادةٌ لكلّ طالبٍ على صفحة (لا جدولٌ بصفوفٍ)؛ ونطاقُ المعلّم بفصوله في `class_certificates_context`.
            "templates/reports/report_viewer.html::href",
        ),
        _DOCUMENT,
    ),
    **dict.fromkeys(("student_import_template", "download_grade_template"), _BLANK),
    **dict.fromkeys(("clinic:monthly_export_xlsx", "clinic:monthly_export_pdf"), _MONTHLY),
}


def _buttons() -> set[str]:
    found: set[str] = set()
    templates = ROOT / "templates"
    for path in templates.rglob("*.html"):
        rel = "templates/" + path.relative_to(templates).as_posix()
        text = path.read_text(encoding="utf-8")
        for match in _BUTTON.finditer(text):
            if match.group(1):
                found.add(match.group(1))
                continue
            tail = text[match.end() : text.find("%}", match.end())]
            found.add(f"{rel}::{'form' if 'name=' in tail else 'href'}")
    return found


def test_every_export_button_is_registered_or_exempt_with_a_reason():
    unknown = sorted(_buttons() - set(REGISTERED) - set(EXEMPT))
    assert not unknown, (
        "زرُّ تصديرٍ بلا نوعٍ مسجَّلٍ في core/exports ولا استثناءٍ بسببه — سجّله بـ"
        f"contract.register_table أو أضفه إلى EXEMPT بسببٍ مكتوب: {unknown}"
    )


def test_no_stale_exemption_remains():
    stale = sorted(set(EXEMPT) - _buttons())
    assert not stale, f"استثناءٌ لم يعد له زرٌّ — احذفه من EXEMPT: {stale}"


def test_a_registered_button_is_not_also_exempt_and_exists():
    assert not set(REGISTERED) & set(EXEMPT)
    assert set(REGISTERED) <= _buttons(), "نوعٌ مسجَّلٌ بلا زرٍّ يستعمله في القوالب"


def test_every_exemption_carries_a_written_reason():
    assert all(reason.strip() for reason in EXEMPT.values())


def test_every_registered_button_kind_is_in_the_central_registry_and_the_contract():
    for url_name, kind in REGISTERED.items():
        assert registry.get(kind) is not None, f"{url_name}: النوعُ {kind} غيرُ مسجَّلٍ في السجلّ المركزيّ"
        assert kind in contract.tables(), f"{url_name}: النوعُ {kind} خارج عقد الجداول"
