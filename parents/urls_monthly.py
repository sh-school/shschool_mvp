"""مساراتُ «التقرير الشهري» (W-20261129-003)."""

from django.urls import path

from . import views_monthly as views
from . import views_monthly_progress as board
from . import views_monthly_publish as publish

_SHEET = "sheet/<uuid:class_id>/<uuid:subject_id>/"

urlpatterns = [
    path("", views.mine, name="monthly_report_mine"),
    path("manage/", views.manage, name="monthly_report_manage"),
    path("settings/", views.officer_settings, name="monthly_report_settings"),
    path("<uuid:cycle_id>/close/", views.close, name="monthly_report_close"),
    path("<uuid:cycle_id>/reopen/", views.reopen, name="monthly_report_reopen"),
    path("<uuid:cycle_id>/progress/", board.progress, name="monthly_report_progress"),
    path("<uuid:cycle_id>/remind/", board.remind, name="monthly_report_remind"),
    path("<uuid:cycle_id>/review/", publish.review, name="monthly_report_review"),
    path("<uuid:cycle_id>/preview/", publish.preview, name="monthly_report_preview"),
    path("<uuid:cycle_id>/approve/", publish.approve, name="monthly_report_approve"),
    path("<uuid:cycle_id>/xlsx/", publish.links_xlsx, name="monthly_report_xlsx"),
    path(_SHEET, views.sheet, name="monthly_report_sheet"),
    path(_SHEET + "save/", views.save, name="monthly_report_save"),
    path(_SHEET + "fill/", views.fill, name="monthly_report_fill"),
]
