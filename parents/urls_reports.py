"""مسارُ المطوّر `parent-reports/` والرابطُ العامّ القصير `r/<رمز>/` (W-20261129-001)."""

from django.urls import path

from . import views_reports as views

urlpatterns = [
    path("r/<str:token>/", views.report_open, name="parent_report_open"),
    path("parent-reports/", views.report_batches, name="parent_report_batches"),
    path(
        "parent-reports/<uuid:batch_id>/",
        views.report_batch_detail,
        name="parent_report_batch",
    ),
    path(
        "parent-reports/<uuid:batch_id>/revoke/",
        views.report_batch_revoke,
        name="parent_report_batch_revoke",
    ),
    path(
        "parent-reports/<uuid:batch_id>/xlsx/",
        views.report_batch_xlsx,
        name="parent_report_batch_xlsx",
    ),
    path(
        "parent-reports/links/<uuid:link_id>/revoke/",
        views.report_link_revoke,
        name="parent_report_link_revoke",
    ),
]
