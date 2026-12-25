import csv
from datetime import date
from io import BytesIO, StringIO

from django.db.models import Count, Q
from django.http import FileResponse, HttpResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from rest_framework import permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from damages.models import Damage
from inspections.models import Inspection

from .serializers import ReportDamageSerializer, ReportInspectionSerializer

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_csv_cell(value):
    """Prevent CSV formula injection by prefixing dangerous leading characters."""
    if value is None:
        return ""
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def _parse_date_param(params, name):
    raw = params.get(name)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValidationError({name: f"Invalid date '{raw}'. Use YYYY-MM-DD."}) from exc


def _grouped_counts(queryset, field_name, choices):
    counts = {value: 0 for value, _ in choices}
    for row in queryset.values(field_name).annotate(total=Count("id", distinct=True)):
        counts[row[field_name]] = row["total"]
    return counts


def _get_filtered_querysets(request):
    """Return role-scoped and query-filtered (damages, inspections) querysets."""
    user = request.user
    params = request.query_params

    start_date = _parse_date_param(params, "start_date")
    end_date = _parse_date_param(params, "end_date")
    if start_date and end_date and start_date > end_date:
        raise ValidationError(
            {"date_range": "start_date must be less than or equal to end_date."}
        )

    damages = Damage.objects.select_related("reported_by", "assigned_to")
    inspections = Inspection.objects.select_related("damage", "inspector")

    if user.role != "ADMIN":
        damages = damages.filter(Q(reported_by=user) | Q(assigned_to=user))
        inspections = inspections.filter(
            Q(inspector=user)
            | Q(damage__reported_by=user)
            | Q(damage__assigned_to=user)
        ).distinct()

    if start_date:
        damages = damages.filter(created_at__date__gte=start_date)
        inspections = inspections.filter(created_at__date__gte=start_date)
    if end_date:
        damages = damages.filter(created_at__date__lte=end_date)
        inspections = inspections.filter(created_at__date__lte=end_date)

    if status_val := params.get("status"):
        damages = damages.filter(status=status_val)
        inspections = inspections.filter(damage__status=status_val)
    if damage_type := params.get("damage_type"):
        damages = damages.filter(damage_type=damage_type)
        inspections = inspections.filter(damage__damage_type=damage_type)
    if severity := params.get("severity"):
        damages = damages.filter(severity=severity)
        inspections = inspections.filter(damage__severity=severity)
    if detection_source := params.get("detection_source"):
        damages = damages.filter(detection_source=detection_source)
        inspections = inspections.filter(damage__detection_source=detection_source)
    if inspection_status := params.get("inspection_status"):
        inspections = inspections.filter(status=inspection_status)

    if user.role == "ADMIN" and (inspector_id := params.get("inspector")):
        damages = damages.filter(
            Q(reported_by_id=inspector_id) | Q(assigned_to_id=inspector_id)
        )
        inspections = inspections.filter(inspector_id=inspector_id)

    return damages, inspections


def _build_summary_payload(damages, inspections):
    return {
        "damages": {
            "total": damages.count(),
            "by_status": _grouped_counts(damages, "status", Damage.Status.choices),
            "by_severity": _grouped_counts(
                damages, "severity", Damage.Severity.choices
            ),
            "by_damage_type": _grouped_counts(
                damages, "damage_type", Damage.DamageType.choices
            ),
            "by_detection_source": _grouped_counts(
                damages, "detection_source", Damage.DetectionSource.choices
            ),
            "records": ReportDamageSerializer(damages, many=True).data,
        },
        "inspections": {
            "total": inspections.count(),
            "by_status": _grouped_counts(
                inspections, "status", Inspection.Status.choices
            ),
            "records": ReportInspectionSerializer(inspections, many=True).data,
        },
    }


class ReportSummaryView(APIView):
    """GET /api/reports/summary/ — Role-scoped JSON summary of damages and inspections."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        damages, inspections = _get_filtered_querysets(request)
        return Response(
            _build_summary_payload(damages, inspections),
            status=status.HTTP_200_OK,
        )


class ReportCSVExportView(APIView):
    """GET /api/reports/export/csv/ — CSV export with formula-injection protection."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        scope = request.query_params.get("scope", "damages")
        if scope not in ("damages", "inspections"):
            raise ValidationError(
                {"scope": "Invalid scope. Choose 'damages' or 'inspections'."}
            )

        damages, inspections = _get_filtered_querysets(request)
        buffer = StringIO()
        writer = csv.writer(buffer)

        if scope == "damages":
            writer.writerow(
                [
                    "ID",
                    "Damage Type",
                    "Severity",
                    "Status",
                    "Detection Source",
                    "AI Confidence",
                    "Location",
                    "Reported By",
                    "Assigned To",
                    "Created At",
                ]
            )
            for item in damages:
                writer.writerow(
                    [
                        _sanitize_csv_cell(item.id),
                        _sanitize_csv_cell(item.damage_type),
                        _sanitize_csv_cell(item.severity),
                        _sanitize_csv_cell(item.status),
                        _sanitize_csv_cell(item.detection_source),
                        _sanitize_csv_cell(item.ai_confidence),
                        _sanitize_csv_cell(item.location_name),
                        _sanitize_csv_cell(item.reported_by.username),
                        _sanitize_csv_cell(
                            item.assigned_to.username if item.assigned_to else ""
                        ),
                        _sanitize_csv_cell(item.created_at.isoformat()),
                    ]
                )
            filename = "drishti_damages_report.csv"
        else:
            writer.writerow(
                [
                    "ID",
                    "Damage ID",
                    "Location",
                    "Inspector",
                    "Status",
                    "Scheduled Date",
                    "Inspected At",
                    "Findings",
                    "Recommended Action",
                    "Created At",
                ]
            )
            for item in inspections:
                writer.writerow(
                    [
                        _sanitize_csv_cell(item.id),
                        _sanitize_csv_cell(item.damage_id),
                        _sanitize_csv_cell(item.damage.location_name),
                        _sanitize_csv_cell(item.inspector.username),
                        _sanitize_csv_cell(item.status),
                        _sanitize_csv_cell(
                            item.scheduled_date.isoformat()
                            if item.scheduled_date
                            else ""
                        ),
                        _sanitize_csv_cell(
                            item.inspected_at.isoformat() if item.inspected_at else ""
                        ),
                        _sanitize_csv_cell(item.findings),
                        _sanitize_csv_cell(item.recommended_action),
                        _sanitize_csv_cell(item.created_at.isoformat()),
                    ]
                )
            filename = "drishti_inspections_report.csv"

        response = HttpResponse(
            buffer.getvalue(),
            content_type="text/csv; charset=utf-8",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class ReportPDFExportView(APIView):
    """GET /api/reports/export/pdf/ — ReportLab PDF summary & tables export."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        damages, inspections = _get_filtered_querysets(request)
        summary = _build_summary_payload(damages, inspections)

        pdf_buffer = BytesIO()
        doc = SimpleDocTemplate(pdf_buffer, pagesize=letter, title="Drishti Report")
        styles = getSampleStyleSheet()
        elements = [
            Paragraph("Drishti Infrastructure Inspection Report", styles["Title"]),
            Spacer(1, 12),
            Paragraph(
                f"Damages Total: {summary['damages']['total']} | "
                f"Inspections Total: {summary['inspections']['total']}",
                styles["Normal"],
            ),
            Spacer(1, 12),
            Paragraph("Damage Records", styles["Heading2"]),
        ]

        damage_rows = [["ID", "Type", "Severity", "Status", "Location", "Reporter"]]
        for item in damages[:50]:
            damage_rows.append(
                [
                    str(item.id),
                    item.damage_type,
                    item.severity,
                    item.status,
                    item.location_name[:35],
                    item.reported_by.username,
                ]
            )
        if len(damage_rows) == 1:
            damage_rows.append(["-", "No damage records found", "-", "-", "-", "-"])

        table_style = TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
        damage_table = Table(damage_rows, repeatRows=1)
        damage_table.setStyle(table_style)
        elements.extend([damage_table, Spacer(1, 16)])

        elements.append(Paragraph("Inspection Records", styles["Heading2"]))
        inspection_rows = [["ID", "Damage ID", "Inspector", "Status", "Findings"]]
        for item in inspections[:50]:
            inspection_rows.append(
                [
                    str(item.id),
                    str(item.damage_id),
                    item.inspector.username,
                    item.status,
                    (item.findings or "-")[:40],
                ]
            )
        if len(inspection_rows) == 1:
            inspection_rows.append(["-", "-", "No inspection records found", "-", "-"])

        inspection_table = Table(inspection_rows, repeatRows=1)
        inspection_table.setStyle(table_style)
        elements.append(inspection_table)

        doc.build(elements)
        pdf_buffer.seek(0)
        return FileResponse(
            pdf_buffer,
            as_attachment=True,
            filename="drishti_report.pdf",
            content_type="application/pdf",
        )
