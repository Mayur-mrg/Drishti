from datetime import timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from damages.models import Damage
from inspections.models import Inspection

User = get_user_model()


class ReportsAPITests(APITestCase):
    def setUp(self):
        self.admin_password = "AdminPassword!123"
        self.admin = User.objects.create_superuser(
            username="rep_admin",
            email="rep_admin@example.com",
            password=self.admin_password,
        )
        self.inspector_password = "InspectorPassword!123"
        self.inspector_one = User.objects.create_user(
            username="rep_insp_1",
            email="rep_insp_1@example.com",
            password=self.inspector_password,
            role=User.Role.INSPECTOR,
        )
        self.inspector_two = User.objects.create_user(
            username="rep_insp_2",
            email="rep_insp_2@example.com",
            password=self.inspector_password,
            role=User.Role.INSPECTOR,
        )
        self.login_url = reverse("login")
        self.summary_url = reverse("report_summary")
        self.csv_url = reverse("report_export_csv")
        self.pdf_url = reverse("report_export_pdf")

    def _authenticate(self, username, password):
        res = self.client.post(
            self.login_url,
            {"username": username, "password": password},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")

    def _seed_records(self):
        self.dmg_one = Damage.objects.create(
            reported_by=self.inspector_one,
            damage_type=Damage.DamageType.POTHOLE,
            severity=Damage.Severity.HIGH,
            status=Damage.Status.PENDING,
            detection_source=Damage.DetectionSource.AI_MODEL,
            ai_confidence=0.95,
            location_name="=SUM(A1:A2)",
        )
        self.dmg_two = Damage.objects.create(
            reported_by=self.inspector_two,
            damage_type=Damage.DamageType.SIGNIFICANT_CRACK,
            severity=Damage.Severity.LOW,
            status=Damage.Status.VERIFIED,
            detection_source=Damage.DetectionSource.MANUAL,
            location_name="+CMD('calc')",
        )
        self.insp_one = Inspection.objects.create(
            damage=self.dmg_one,
            inspector=self.inspector_one,
            assigned_by=self.admin,
            status=Inspection.Status.COMPLETED,
            findings="@formula_finding",
        )
        self.insp_two = Inspection.objects.create(
            damage=self.dmg_two,
            inspector=self.inspector_two,
            assigned_by=self.admin,
            status=Inspection.Status.SCHEDULED,
            findings="-1+1",
        )

    def test_unauthenticated_rejected(self):
        self.assertEqual(
            self.client.get(self.summary_url).status_code, status.HTTP_401_UNAUTHORIZED
        )
        self.assertEqual(
            self.client.get(self.csv_url).status_code, status.HTTP_401_UNAUTHORIZED
        )
        self.assertEqual(
            self.client.get(self.pdf_url).status_code, status.HTTP_401_UNAUTHORIZED
        )

    def test_empty_data_summary_csv_and_pdf(self):
        self._authenticate(self.admin.username, self.admin_password)

        summary_res = self.client.get(self.summary_url)
        self.assertEqual(summary_res.status_code, status.HTTP_200_OK)
        self.assertEqual(summary_res.data["damages"]["total"], 0)
        self.assertEqual(summary_res.data["inspections"]["total"], 0)

        csv_res = self.client.get(self.csv_url)
        self.assertEqual(csv_res.status_code, status.HTTP_200_OK)
        self.assertIn("text/csv", csv_res["Content-Type"])
        self.assertIn("drishti_damages_report.csv", csv_res["Content-Disposition"])

        pdf_res = self.client.get(self.pdf_url)
        self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pdf_res["Content-Type"], "application/pdf")
        self.assertIn("drishti_report.pdf", pdf_res["Content-Disposition"])
        pdf_bytes = b"".join(pdf_res.streaming_content)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))

    def test_role_scoping_and_filters(self):
        self._seed_records()

        # Inspector_one sees only dmg_one and insp_one
        self._authenticate(self.inspector_one.username, self.inspector_password)
        insp_res = self.client.get(self.summary_url)
        self.assertEqual(insp_res.status_code, status.HTTP_200_OK)
        self.assertEqual(insp_res.data["damages"]["total"], 1)
        self.assertEqual(insp_res.data["inspections"]["total"], 1)

        # Admin sees all, and filters work
        self._authenticate(self.admin.username, self.admin_password)
        admin_res = self.client.get(self.summary_url)
        self.assertEqual(admin_res.data["damages"]["total"], 2)
        self.assertEqual(admin_res.data["inspections"]["total"], 2)

        filtered = self.client.get(
            f"{self.summary_url}?severity=HIGH&inspection_status=COMPLETED"
        )
        self.assertEqual(filtered.status_code, status.HTTP_200_OK)
        self.assertEqual(filtered.data["damages"]["total"], 1)
        self.assertEqual(filtered.data["inspections"]["total"], 1)

        # Date range filter
        tomorrow = (timezone.now().date() + timedelta(days=1)).isoformat()
        future_res = self.client.get(f"{self.summary_url}?start_date={tomorrow}")
        self.assertEqual(future_res.status_code, status.HTTP_200_OK)
        self.assertEqual(future_res.data["damages"]["total"], 0)

        # Invalid date range rejected
        bad_range = self.client.get(
            f"{self.summary_url}?start_date=2026-12-30&end_date=2026-12-01"
        )
        self.assertEqual(bad_range.status_code, status.HTTP_400_BAD_REQUEST)

    def test_csv_export_scoping_and_formula_sanitization(self):
        self._seed_records()
        self._authenticate(self.admin.username, self.admin_password)

        dmg_csv = self.client.get(f"{self.csv_url}?scope=damages")
        self.assertEqual(dmg_csv.status_code, status.HTTP_200_OK)
        dmg_text = dmg_csv.content.decode("utf-8")
        self.assertIn("'=SUM(A1:A2)", dmg_text)
        self.assertIn("'+CMD('calc')", dmg_text)

        insp_csv = self.client.get(f"{self.csv_url}?scope=inspections")
        self.assertEqual(insp_csv.status_code, status.HTTP_200_OK)
        self.assertIn("drishti_inspections_report.csv", insp_csv["Content-Disposition"])
        insp_text = insp_csv.content.decode("utf-8")
        self.assertIn("'@formula_finding", insp_text)
        self.assertIn("'-1+1", insp_text)

        bad_scope = self.client.get(f"{self.csv_url}?scope=invalid")
        self.assertEqual(bad_scope.status_code, status.HTTP_400_BAD_REQUEST)

        # Inspector CSV only includes accessible records
        self._authenticate(self.inspector_one.username, self.inspector_password)
        scoped_csv = self.client.get(f"{self.csv_url}?scope=damages").content.decode(
            "utf-8"
        )
        self.assertIn("'=SUM(A1:A2)", scoped_csv)
        self.assertNotIn("'+CMD('calc')", scoped_csv)
