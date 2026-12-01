from django.urls import path

from . import exit_views, quick_views, referral_views, supply_views, views

app_name = "clinic"

urlpatterns = [
    path("", views.clinic_dashboard, name="dashboard"),
    path("counts/", views.clinic_counts, name="counts"),
    path("exit-card/", exit_views.exit_card_page, name="exit_card"),
    path("exit-card/excuse/", exit_views.exit_card_excuse, name="exit_card_excuse"),
    path("exit-card/<uuid:pk>/<slug:step>/", exit_views.exit_card_moment, name="exit_card_moment"),
    path("student/<uuid:student_id>/record/", views.student_health_record, name="health_record"),
    path("needs-care/import/", views.needs_care_import, name="needs_care_import"),
    path("visit/new/", views.record_visit, name="record_visit"),
    path("quick/", quick_views.quick_entry, name="quick_entry"),
    path("quick/search/", quick_views.quick_search, name="quick_search"),
    path("quick/class/", quick_views.quick_class, name="quick_class"),
    path("quick/recent/", quick_views.quick_recent, name="quick_recent"),
    path("quick/pick/", quick_views.quick_pick, name="quick_pick"),
    path("quick/start/", quick_views.quick_start, name="quick_start"),
    path("quick/receive/", quick_views.quick_receive, name="quick_receive"),
    path("quick/incoming/", quick_views.quick_incoming, name="quick_incoming"),
    path("quick/queue/", quick_views.quick_queue, name="quick_queue"),
    path("quick/<uuid:visit_id>/service/", quick_views.quick_service, name="quick_service"),
    path("quick/<uuid:visit_id>/close/", quick_views.quick_close, name="quick_close"),
    path("visit/new/<uuid:student_id>/", views.record_visit, name="record_visit_student"),
    path("visits/", views.visits_list, name="visits_list"),
    path("visits/export/xlsx/", views.visits_export_xlsx, name="visits_export_xlsx"),
    path("visits/export/pdf/", views.visits_export_pdf, name="visits_export_pdf"),
    path("referrals/", referral_views.referrals_list, name="referrals"),
    path(
        "referrals/<uuid:referral_id>/close/", referral_views.referral_close, name="referral_close"
    ),
    path(
        "referrals/<uuid:referral_id>/receipt/",
        referral_views.referral_receipt,
        name="referral_receipt",
    ),
    path(
        "visit/<uuid:visit_id>/confirm-referral/",
        views.confirm_referral_notice,
        name="confirm_referral_notice",
    ),
    path("supplies/", supply_views.supplies_list, name="supplies"),
    path("supplies/add/", supply_views.supply_add, name="supply_add"),
    path("supplies/<uuid:item_id>/delete/", supply_views.supply_delete, name="supply_delete"),
    path("statistics/", views.health_statistics, name="statistics"),
    # التقريرُ الشهريّ (CLN-09 وCLN-14): عرضٌ رفيعٌ على الباني المسجَّل بقدرة `clinic.export`.
    path("statistics/export/xlsx/", views.monthly_export_xlsx, name="monthly_export_xlsx"),
    path("statistics/export/pdf/", views.monthly_export_pdf, name="monthly_export_pdf"),
    path("metrics/", views.clinic_metrics, name="metrics"),
    path("api/charts/", views.api_clinic_charts, name="api_clinic_charts"),
]
