"""
quality/urls.py — الإصلاح #4: إضافة مسارات لجنة المنفذين
"""

from django.urls import path

from . import (
    evaluation_views,
    grievance_views,
    ministry_followups_views,
    observation_views,
    school_plan_actions_views,
    school_plans_views,
    supervisor_followup_send_views,
    supervisor_followup_views,
    views,
)

urlpatterns = [
    # ── متابعةُ أداء المشرف الإداريّ (نموذج 19) ──────────────
    path(
        "supervisor-follow-ups/",
        supervisor_followup_views.supervisor_followup_list,
        name="supervisor_followup_list",
    ),
    path(
        "supervisor-follow-ups/new/<uuid:supervisor_id>/",
        supervisor_followup_views.supervisor_followup_new,
        name="supervisor_followup_new",
    ),
    path(
        "supervisor-follow-ups/<uuid:pk>/",
        supervisor_followup_views.supervisor_followup_detail,
        name="supervisor_followup_detail",
    ),
    path(
        "supervisor-follow-ups/<uuid:pk>/edit/",
        supervisor_followup_views.supervisor_followup_edit,
        name="supervisor_followup_edit",
    ),
    path(
        "supervisor-follow-ups/<uuid:pk>/pdf/",
        supervisor_followup_views.supervisor_followup_pdf,
        name="supervisor_followup_pdf",
    ),
    path(
        "supervisor-follow-ups/<uuid:pk>/pdf/view/",
        supervisor_followup_views.supervisor_followup_pdf_view,
        name="supervisor_followup_pdf_view",
    ),
    path(
        "supervisor-follow-ups/<uuid:pk>/send/",
        supervisor_followup_send_views.supervisor_followup_send,
        name="supervisor_followup_send",
    ),
    path(
        "supervisor-follow-ups/<uuid:pk>/acknowledge/",
        supervisor_followup_send_views.supervisor_followup_acknowledge,
        name="supervisor_followup_acknowledge",
    ),
    path(
        "supervisor-follow-ups/<uuid:pk>/delete/",
        supervisor_followup_views.supervisor_followup_delete,
        name="supervisor_followup_delete",
    ),
    # ── متابعاتُ الوزارة ──────────
    path(
        "ministry-follow-ups/",
        ministry_followups_views.ministry_followups_board,
        name="ministry_followups_board",
    ),
    path(
        "ministry-follow-ups/new/",
        ministry_followups_views.ministry_followup_new,
        name="ministry_followup_new",
    ),
    path(
        "ministry-follow-ups/my-recommendations/",
        ministry_followups_views.ministry_recommendations_mine,
        name="ministry_recommendations_mine",
    ),
    path(
        "ministry-follow-ups/recommendations/<uuid:pk>/update/",
        ministry_followups_views.ministry_recommendation_update,
        name="ministry_recommendation_update",
    ),
    path(
        "ministry-follow-ups/recommendations/<uuid:pk>/evidence/",
        ministry_followups_views.ministry_recommendation_evidence,
        name="ministry_recommendation_evidence",
    ),
    path(
        "ministry-follow-ups/<uuid:pk>/",
        ministry_followups_views.ministry_followup_detail,
        name="ministry_followup_detail",
    ),
    path(
        "ministry-follow-ups/<uuid:pk>/edit/",
        ministry_followups_views.ministry_followup_edit,
        name="ministry_followup_edit",
    ),
    path(
        "ministry-follow-ups/<uuid:pk>/delete/",
        ministry_followups_views.ministry_followup_delete,
        name="ministry_followup_delete",
    ),
    path(
        "ministry-follow-ups/<uuid:pk>/files/<uuid:file_pk>/",
        ministry_followups_views.ministry_followup_download,
        name="ministry_followup_download",
    ),
    # ── سجلّ الخطط المدرسية ──────────
    path("school-plans/", school_plans_views.school_plans_board, name="school_plans_board"),
    path(
        "school-plans/by-title/",
        school_plans_views.school_plans_by_title,
        name="school_plans_by_title",
    ),
    path("school-plans/mine/", school_plans_views.school_plans_mine, name="school_plans_mine"),
    path(
        "school-plans/<uuid:pk>/",
        school_plans_views.school_plan_detail,
        name="school_plan_detail",
    ),
    path(
        "school-plans/<uuid:pk>/assign/",
        school_plans_views.school_plan_assign,
        name="school_plan_assign",
    ),
    path(
        "school-plans/<uuid:pk>/upload/",
        school_plans_views.school_plan_upload,
        name="school_plan_upload",
    ),
    path(
        "school-plans/<uuid:pk>/approve/",
        school_plans_views.school_plan_approve,
        name="school_plan_approve",
    ),
    path(
        "school-plans/<uuid:pk>/return/",
        school_plans_views.school_plan_return,
        name="school_plan_return",
    ),
    path(
        "school-plans/<uuid:pk>/files/<uuid:file_pk>/",
        school_plans_views.school_plan_download,
        name="school_plan_download",
    ),
    path(
        "school-plans/<uuid:pk>/actions/import/",
        school_plan_actions_views.school_plan_actions_import,
        name="school_plan_actions_import",
    ),
    path(
        "school-plans/<uuid:pk>/actions/followup/",
        school_plan_actions_views.school_plan_actions_followup,
        name="school_plan_actions_followup",
    ),
    path(
        "school-plans/actions/",
        school_plan_actions_views.school_plan_actions_board,
        name="school_plan_actions_board",
    ),
    path(
        "school-plans/<uuid:pk>/actions/template/",
        school_plan_actions_views.school_plan_actions_template,
        name="school_plan_actions_template",
    ),
    # ── الإشراف على أداء المعلّم (الملاحظة الصفّية) ──────────
    path("observations/", observation_views.observation_list, name="observation_list"),
    path("observations/new/", observation_views.observation_create, name="observation_create"),
    path(
        "observations/teacher-schedule/",
        observation_views.observation_teacher_schedule,
        name="observation_teacher_schedule",
    ),
    path(
        "observations/archive/",
        observation_views.observation_archive,
        name="observation_archive",
    ),
    path(
        "observations/<uuid:obs_id>/restore/",
        observation_views.observation_restore,
        name="observation_restore",
    ),
    path(
        "observations/self/new/",
        observation_views.observation_self_create,
        name="observation_self_create",
    ),
    path(
        "observations/peer/new/",
        observation_views.observation_peer_create,
        name="observation_peer_create",
    ),
    path(
        "observations/<uuid:obs_id>/",
        observation_views.observation_detail,
        name="observation_detail",
    ),
    path(
        "observations/<uuid:obs_id>/edit/",
        observation_views.observation_edit,
        name="observation_edit",
    ),
    path(
        "observations/<uuid:obs_id>/submit/",
        observation_views.observation_submit,
        name="observation_submit",
    ),
    path(
        "observations/<uuid:obs_id>/withdraw/",
        observation_views.observation_withdraw,
        name="observation_withdraw",
    ),
    path(
        "observations/<uuid:obs_id>/reopen/",
        observation_views.observation_reopen,
        name="observation_reopen",
    ),
    path(
        "observations/<uuid:obs_id>/delete/",
        observation_views.observation_delete,
        name="observation_delete",
    ),
    path(
        "observations/<uuid:obs_id>/acknowledge/",
        observation_views.observation_acknowledge,
        name="observation_acknowledge",
    ),
    path(
        "observations/<uuid:obs_id>/pdf/",
        observation_views.observation_pdf,
        name="observation_pdf",
    ),
    path(
        "observations/<uuid:obs_id>/pdf/view/",
        observation_views.observation_pdf_view,
        name="observation_pdf_view",
    ),
    path(
        "observations/<uuid:obs_id>/send/",
        observation_views.observation_send,
        name="observation_send",
    ),
    # ── Phase 6: تقييم الموظفين ─────────────────────────────
    path("evaluations/", evaluation_views.evaluation_dashboard, name="evaluation_dashboard"),
    path(
        "evaluations/employee/<uuid:employee_id>/",
        evaluation_views.create_evaluation,
        name="create_evaluation",
    ),
    path(
        "evaluations/approve/<uuid:eval_id>/",
        evaluation_views.approve_evaluation,
        name="approve_evaluation",
    ),
    path(
        "evaluations/receipt/<uuid:eval_id>/",
        evaluation_views.record_evaluation_receipt,
        name="record_evaluation_receipt",
    ),
    path(
        "evaluations/grievances/",
        grievance_views.evaluation_grievances,
        name="evaluation_grievances",
    ),
    path(
        "evaluations/grievance/<uuid:eval_id>/",
        grievance_views.file_evaluation_grievance,
        name="file_evaluation_grievance",
    ),
    path(
        "evaluations/grievance/<uuid:eval_id>/decision/",
        grievance_views.record_grievance_decision,
        name="record_grievance_decision",
    ),
    path(
        "evaluations/acknowledge/<uuid:eval_id>/",
        evaluation_views.acknowledge_evaluation,
        name="acknowledge_evaluation",
    ),
    path("evaluations/mine/", evaluation_views.my_evaluations, name="my_evaluations"),
    # ── الخطة التشغيلية ──────────────────────────────────────
    path("", views.plan_dashboard, name="quality_dashboard"),
    path("domain/<uuid:domain_id>/", views.domain_detail, name="domain_detail"),
    path("procedure/<uuid:proc_id>/", views.procedure_detail, name="procedure_detail"),
    path(
        "procedure/<uuid:proc_id>/status/", views.update_procedure_status, name="update_proc_status"
    ),
    path("procedure/<uuid:proc_id>/approve/", views.approve_procedure, name="approve_procedure"),
    path("procedure/<uuid:proc_id>/evidence/", views.upload_evidence, name="upload_evidence"),
    path("my-procedures/", views.my_procedures, name="my_procedures"),
    # ── قوائم التنفيذ والمراجعة ───────────────────────────────
    path("execution/", views.execution_list, name="execution_list"),
    path("review/", views.review_list, name="review_list"),
    # ── Modals (HTMX partials) ────────────────────────────────
    path(
        "procedure/<uuid:proc_id>/update-modal/",
        views.task_update_modal,
        name="task_update_modal",
    ),
    path(
        "procedure/<uuid:proc_id>/review-modal/",
        views.review_evaluate_modal,
        name="review_evaluate_modal",
    ),
    path(
        "procedure/<uuid:proc_id>/toggle-evidence/",
        views.toggle_evidence_request,
        name="toggle_evidence_request",
    ),
    path("report/", views.progress_report, name="quality_report"),
    # ── لجنة المراجعة الذاتية ─────────────────────────────────
    path("committee/", views.quality_committee, name="quality_committee"),
    path("committee/add/", views.add_committee_member, name="add_committee_member"),
    path(
        "committee/remove/<uuid:member_id>/",
        views.remove_committee_member,
        name="remove_committee_member",
    ),
    # ── لجنة منفذي الخطة التشغيلية (الإصلاح #4 — جديد) ───────
    path("executor-committee/", views.executor_committee, name="executor_committee"),
    path(
        "executor-committee/member/<uuid:member_id>/",
        views.executor_member_detail,
        name="executor_member_detail",
    ),
    path("executor-committee/add/", views.add_committee_member, name="add_executor_member"),
    path(
        "executor-committee/remove/<uuid:member_id>/",
        views.remove_committee_member,
        name="remove_executor_member",
    ),
    # ── ربط المنفذين ─────────────────────────────────────────
    path("executor-mapping/", views.executor_mapping, name="executor_mapping"),
    path("executor-mapping/save/", views.save_executor_mapping, name="save_executor_mapping"),
    path("executor-mapping/apply-all/", views.apply_all_mappings, name="apply_all_mappings"),
    # ── تقرير PDF ───────────────────────────────────────────────
    path("report/pdf/", views.progress_report_pdf, name="quality_report_pdf"),
]
# (already imported views above)
