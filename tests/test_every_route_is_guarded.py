"""[SECURITY] لا مسارَ في المنصّة بلا حراسةٍ على الدور — إلّا ما استُثني باسمه وسببه.

الوسيطُ يفرض تسجيلَ الدخول على كلّ مسار، وهذا صحيح. لكنّ «مسجَّلَ الدخول» ليس صلاحيّة:
مراجعةُ 2026-09-13 وجدت خمسةَ مواضع تكتفي به، فبلغ الطالبُ سجلَّ حضور المدرسة ودرجاتِ
زملائه وأسماءَ الكادر (أُصلحت في #222 و#223). وكلُّها من فئةٍ واحدة: شاشةٌ أو نقطةُ API
نُسي حارسُها، ولا بوّابةَ وحدةٍ فوقها تلتقط النسيان.

فهذا الحارسُ يمشي كلَّ مسارٍ من ``get_resolver()`` ويطلب لكلٍّ واحداً من:

- **بوّابةَ وحدة** في ``module_registry`` تطابق بادئتَه (كما يطابقها الوسيط)؛
- **أو حارسَ دورٍ** على الدالّة (``_required_roles`` من ``role_required``/``department_scoped``)؛
- **أو صلاحيّةَ DRF** غيرَ «مسجَّل الدخول» و«الجميع»؛
- **أو استثناءً مسمّى** في ``GUARDED_INSIDE`` أو ``OPEN_BY_DESIGN`` بسببه.

والاستثناءُ ليس ثغرة: شاشةُ الإسناد تفحص القدرةَ ونطاقَ القسم داخلَها، والإشعاراتُ بياناتُ
صاحبها وحدَه. لكنّه يُكتب هنا، فيراه المراجعُ ويسأل عنه — لا يمرّ صامتاً كما مرّت الخمسة.
"""

import re

from django.conf import settings
from django.urls import URLPattern, URLResolver, get_resolver

from core.middleware import EXEMPT
from core.module_registry import get_protected_paths

#: صلاحيّاتُ DRF التي لا تقول شيئاً عن الدور.
_NOT_A_ROLE_CHECK = {"IsAuthenticated", "AllowAny"}

#: يفحص الصلاحيّةَ داخلَه — القدرةَ أو الكائنَ أو صاحبَ البيانات. المسارُ ← أين يُفحص.
GUARDED_INSIDE = {
    "teacher/classes/": "الخدمةُ: `class_grid.classes_for` (إسنادٌ/جناحٌ/قيادةٌ) أو `attendance.mark` للمنتقي — والمفتاحُ مطفأً 404",
    "teacher/classes/<uuid:class_id>/grid/": "`class_grid.page` — `can_read_grid` من الإسناد والجناح والدور، وغيرُ المخوَّل 404 (W-20261006-005)",
    "teacher/classes/<uuid:class_id>/grid/live/": "`class_grid_live.live_payload` — `can_read_grid` قبل أيّ قراءةٍ من الذاكرة المشتركة، وغيرُ المخوَّل 403 ليتوقّف الاستطلاع (W-20261012-015)",
    "teacher/classes/<uuid:class_id>/grid/save/": "`class_grid.save_column` — `can_write_grid` لحظةَ الكتابة بتوقيت المدرسة وPOST+CSRF، وغيرُ المخوَّل 404",
    "teacher/classes/<uuid:class_id>/grid/exit/": "`class_grid.exit_action` — `can_read_grid` ثمّ `can_write_grid` للحصّة الجارية، ومسارُ `ClassExit` القائم، وغيرُ المخوَّل 404",
    "teacher/classes/<uuid:class_id>/grid/late/": "`class_grid.mark_late_now` — `can_read_grid` ثمّ `can_write_grid` في `save_column`، وغيرُ المخوَّل 404",
    "teacher/classes/<uuid:class_id>/grid/history/<uuid:student_id>/<int:number>/": "`class_grid.history` — `can_read_grid` والطالبُ من كشف الشعبة، وغيرُ المخوَّل 404",
    "academic/assignments/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    "academic/assignments/entry/": "_guard() ثمّ ASSIGNMENT_ENTRY_TOGGLE في set_coordinator_entry_paused",
    "academic/assignments/subjects/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    "academic/assignments/<uuid:teacher_id>/add/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    "academic/assignments/<uuid:teacher_id>/load/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    "academic/assignments/<uuid:teacher_id>/cancel-transfer/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    "academic/assignments/<uuid:teacher_id>/department/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    "academic/assignments/<uuid:teacher_id>/preparation/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    "academic/assignments/<uuid:teacher_id>/<slug:action>/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    **dict.fromkeys(
        (
            "parent-reports/",
            "parent-reports/<uuid:batch_id>/",
            "parent-reports/<uuid:batch_id>/revoke/",
            "parent-reports/<uuid:batch_id>/xlsx/",
            "parent-reports/links/<uuid:link_id>/revoke/",
        ),
        "developer_only — superuser أو مجموعة developers (تقاريرُ أولياء الأمور، W-20261129-001)",
    ),
    **dict.fromkeys(
        (
            "monthly-report/manage/",
            "monthly-report/<uuid:cycle_id>/close/",
            "monthly-report/<uuid:cycle_id>/reopen/",
            "monthly-report/<uuid:cycle_id>/review/",
            "monthly-report/<uuid:cycle_id>/preview/",
            "monthly-report/<uuid:cycle_id>/approve/",
            "monthly-report/<uuid:cycle_id>/xlsx/",
        ),
        "`is_officer` — منحُ «مسؤول التقرير الشهري» أو المطوّر، وغيرُه 403 (W-20261129-003)",
    ),
    "monthly-report/settings/": "`can_grant_officer` — مانحو القدرات المفوَّضة وحدَهم، وغيرُهم 403",
    "monthly-report/<uuid:cycle_id>/progress/": "`is_officer`، أو المنسّقُ لقسمه وحدَه قراءةً، وغيرُهما 403",
    "monthly-report/<uuid:cycle_id>/remind/": "`reminder_scope` — المسؤولُ للمنسّقين، والمنسّقُ لقسمه، وغيرُهما 403",
    "monthly-report/": "أحمالُ المستخدم نفسِه من الإسناد وحدَها",
    **dict.fromkeys(
        (
            "monthly-report/sheet/<uuid:class_id>/<uuid:subject_id>/",
            "monthly-report/sheet/<uuid:class_id>/<uuid:subject_id>/save/",
            "monthly-report/sheet/<uuid:class_id>/<uuid:subject_id>/fill/",
        ),
        "`own_load_or_404` — إسنادُ المستخدم نفسِه في دورةٍ مفتوحة، وإلا 404/403",
    ),
    "academic/assignments/row/<uuid:assignment_id>/periods/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    "academic/assignments/row/<uuid:assignment_id>/double/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    "academic/assignments/row/<uuid:assignment_id>/parallel/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    "academic/assignments/row/<uuid:assignment_id>/remove/": "_guard() — قدرةُ الإدخال/المراجعة/الاعتماد، ونطاقُ قسم المنسّق",
    "dbmedia/<path:name>": "_authorize() — مالكُ الملفّ أو الدورُ المسجَّل له، وإلّا 404 (fail-closed)",
    "search/": "الطلبةُ للكادر، والرقمُ الشخصيُّ لشؤون الطلبة، والكادرُ للمدير (#222)",
    "styleguide/icons/": "developer_only — superuser أو مجموعة developers",
    "styleguide/components/": "developer_only — superuser أو مجموعة developers",
    "styleguide/layouts/": "developer_only — superuser أو مجموعة developers",
    "roadmap/": "developer_only — superuser أو مجموعة developers",
    "exports/<uuid:job_id>/": "get_object_or_404(job, school, requested_by) — صاحبُ الطلب في مدرسته وحدَه؛ والقدرةُ تُفحص في respond_export وفي العامل",
    "exports/<uuid:job_id>/status/": "get_object_or_404(job, school, requested_by) — صاحبُ الطلب في مدرسته وحدَه؛ والقدرةُ تُفحص في respond_export وفي العامل",
    "exports/<uuid:job_id>/download/": "get_object_or_404(job, school, requested_by) — صاحبُ الطلب في مدرسته وحدَه، وكلُّ جلبةٍ تُدقَّق؛ والقدرةُ تُفحص في respond_export وفي العامل",
    "academic/reports/<slug:report>/xlsx/": "`respond_export` — قدرةُ السجلّ `academic.reports_school` تُفحص قبل أيّ قراءة، وغيرُ المخوَّل 403 (W-20261109-007)",
    "academic/reports/<slug:report>/pdf/": "`respond_export` — قدرةُ السجلّ `academic.reports_school` تُفحص قبل أيّ قراءة، وغيرُ المخوَّل 403 (W-20261109-007)",
    "roadmap/items/new/": "developer_only — superuser أو مجموعة developers (إضافةُ بند)",
    "roadmap/items/<str:code>/": "developer_only — superuser أو مجموعة developers",
    "roadmap/decisions/<str:code>/": "developer_only — superuser أو مجموعة developers",
    "roadmap/checklist/<str:code>/": "developer_only — superuser أو مجموعة developers",
    "command-center/": "developer_only — superuser أو مجموعة developers (مركز قيادة الجودة، QCC-01b)",
    "command-center/snapshot/": "developer_only — superuser أو مجموعة developers (لقطةُ المركز JSON)",
    "command-center/status/": "developer_only — superuser أو مجموعة developers (حالةُ اليوم للمالك، W-20261002-022)",
    "docs/": "developer_only — superuser أو مجموعة developers (عارضُ md)",
    "docs/^(?P<doc_path>.+\\.md)/?$": "developer_only — superuser أو مجموعة developers (عارضُ md)",
    "docs/_asset/<path:rel_path>": "developer_only — superuser أو مجموعة developers (صورُ md)",
    "docs/_search/": "developer_only — superuser أو مجموعة developers (بحثُ محتوى md)",
    "developer-feedback/inbox/": "DeveloperOnlyMixin",
    "developer-feedback/inbox/<int:pk>/": "DeveloperOnlyMixin",
    "developer-feedback/broadcast/send/": "developer_only — superuser أو مجموعة developers (تأليفُ رسالةٍ لمستخدمين)",
    "developer-feedback/broadcast/sent/": "DeveloperOnlyMixin",
    "developer-feedback/broadcast/recipient-count/": "developer_only — superuser أو مجموعة developers (عدّادُ المستلِمين)",
    "developer-feedback/onboarding/": "NotStudentMixin — ورسائلُ المستخدم لنفسه",
    "developer-feedback/send/": "OnboardingRequiredMixin — يكتب رسالتَه هو",
    "developer-feedback/success/": "NotStudentMixin — صفحةُ تأكيدٍ بلا بيانات",
    "developer-feedback/my-messages/": "الاستعلامُ filter(user=request.user)",
    "developer-feedback/my-messages/<int:pk>/edit/": "الاستعلامُ filter(user=request.user)",
    "api/v1/erasure/request/": "وليُّ الأمر لأبنائه وحدَهم، أو المدير — وإلّا 403",
    "api/v1/erasure/requests/<uuid:request_id>/": "مقدِّمُ الطلب أو المدير — وإلّا 403",
    "api/v1/library/borrowings/": "المدرسةُ لـLIBRARY_BORROWINGS_ALL، ولغيرهم استعاراتُهم وأبنائهم (#223)",
    "api/v1/me/": "بياناتُ المستخدم نفسِه",
    "api/v1/notifications/": "filter(user=request.user)",
    "api/v1/notifications/<uuid:notif_id>/read/": "get_object_or_404(..., user=request.user)",
    "api/v1/notifications/mark-all-read/": "filter(user=request.user)",
    "api/v1/notification-preferences/": "تفضيلاتُ المستخدم نفسِه",
    "teacher/weekly-schedule/export/status/<uuid:job_id>/": (
        "get_object_or_404(..., school=request.school, requested_by=request.user)"
    ),
}

#: مفتوحٌ لكلّ مسجَّلٍ بقصد — المسارُ ← لماذا لا يكشف بياناتِ غيره.
OPEN_BY_DESIGN = {
    "": "تحويلٌ إلى لوحة التحكّم",
    "status/": "حالةُ الخدمة (القاعدة والذاكرة المؤقّتة) — بلا بياناتِ أشخاص",
    "styleguide/": "تحويلٌ دائمٌ (301) إلى دليل الهويّة — لا يعرض شيئاً",
    "academic/evaluations/": "_stub_view — صفحةٌ قيد الإنشاء بلا بيانات",
    "academic/departments/": "_stub_view — صفحةٌ قيد الإنشاء بلا بيانات",
    "academic/test-analytics/": "_stub_view — صفحةٌ قيد الإنشاء بلا بيانات",
    "academic/department-reports/": "_stub_view — صفحةٌ قيد الإنشاء بلا بيانات",
    "academic/e-learning/": "_stub_view — صفحةٌ قيد الإنشاء بلا بيانات",
    "academic/class-performance/": "_stub_view — صفحةٌ قيد الإنشاء بلا بيانات",
    "academic/underperformance/": "_stub_view — صفحةٌ قيد الإنشاء بلا بيانات",
    "api/v1/library/books/": "فهرسُ الكتب — لا بياناتِ أشخاص",
    "api/v1/schema/": "مخطّطُ الـAPI — والوسيطُ يفرض الدخولَ على /api/",
    "api/v1/docs/": "توثيقُ الـAPI",
    "api/v1/redoc/": "توثيقُ الـAPI",
    "rum/collect/": "beacon القياس الميدانيّ (Q-04): يردّ 204 دائماً، لا يقرأ جلسةً ولا مستخدماً ولا يخزّن IP، والحمولةُ بلا هويّة (rum.parse)؛ مطفأٌ ما دام RUM_ENDPOINT فارغاً",
}

if settings.API_JWT_ENABLED:
    # بابُ الدخول نفسُه — لا يُفتح إلّا بالراية (test_api_jwt_disabled.py).
    OPEN_BY_DESIGN["api/v1/auth/token/"] = "إصدارُ رمز JWT — بابُ الدخول نفسُه"
    OPEN_BY_DESIGN["api/v1/auth/token/refresh/"] = "تجديدُ رمز JWT"


def _walk(patterns, prefix=""):
    for p in patterns:
        if isinstance(p, URLResolver):
            yield from _walk(p.url_patterns, prefix + str(p.pattern))
        elif isinstance(p, URLPattern):
            yield prefix + str(p.pattern), p.callback


def _sample(route):
    path = re.sub(r"<[^>]+>", "x", route.lstrip("^").rstrip("$")).replace("\\", "")
    return "/" + path


def _has_role_guard(callback):
    seen = set()
    fn = callback
    while fn is not None and id(fn) not in seen:
        seen.add(id(fn))
        if getattr(fn, "_required_roles", None) is not None:
            return True
        fn = getattr(fn, "__wrapped__", None)
    return False


def _drf_role_check(callback):
    cls = getattr(callback, "cls", None) or getattr(callback, "view_class", None)
    perms = getattr(cls, "permission_classes", None)
    if perms is None:
        return None
    names = {getattr(p, "__name__", str(p)) for p in perms}
    return bool(names - _NOT_A_ROLE_CHECK)


def _unguarded():
    gates = get_protected_paths()
    found = {}
    for route, callback in _walk(get_resolver().url_patterns):
        path = _sample(route)
        if any(path.startswith(e) for e in EXEMPT):
            continue
        if any(path.startswith(prefix) for prefix in gates):
            continue
        drf = _drf_role_check(callback)
        if drf is True or (drf is None and _has_role_guard(callback)):
            continue
        found[route] = f"{callback.__module__}.{getattr(callback, '__qualname__', callback)}"
    return found


def test_every_route_has_a_gate_a_guard_or_a_named_reason():
    named = GUARDED_INSIDE.keys() | OPEN_BY_DESIGN.keys()
    offenders = {r: v for r, v in _unguarded().items() if r not in named}

    assert not offenders, (
        f"{len(offenders)} مساراً يكتفي بتسجيل الدخول — أضف حارسَ دور، أو سمِّه هنا بسببه:\n  "
        + "\n  ".join(f"{r}  ←  {v}" for r, v in sorted(offenders.items()))
    )


def test_every_named_exception_still_exists():
    """استثناءٌ زال مسارُه يُحذف — وإلّا صار بابَ مرورٍ لمسارٍ جديدٍ بالاسم نفسه."""
    live = {route for route, _ in _walk(get_resolver().url_patterns)}
    stale = (GUARDED_INSIDE.keys() | OPEN_BY_DESIGN.keys()) - live

    assert not stale, sorted(stale)


def test_the_sweep_actually_finds_routes():
    """مسحٌ لا يرى شيئاً ينجح كاذباً."""
    routes = list(_walk(get_resolver().url_patterns))

    assert len(routes) > 300, len(routes)
