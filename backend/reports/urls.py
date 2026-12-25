from django.urls import path

from .views import ReportCSVExportView, ReportPDFExportView, ReportSummaryView

urlpatterns = [
    path("summary/", ReportSummaryView.as_view(), name="report_summary"),
    path("export/csv/", ReportCSVExportView.as_view(), name="report_export_csv"),
    path("export/pdf/", ReportPDFExportView.as_view(), name="report_export_pdf"),
]
