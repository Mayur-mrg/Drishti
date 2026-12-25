from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from damages.models import Damage

User = get_user_model()


class DashboardStatsAPITests(APITestCase):
    def setUp(self):
        self.admin_password = "AdminPassword!123"
        self.admin = User.objects.create_superuser(
            username="dash_admin",
            email="dash_admin@example.com",
            password=self.admin_password,
        )
        self.inspector_password = "InspectorPassword!123"
        self.inspector_active = User.objects.create_user(
            username="dash_insp_active",
            email="insp_active@example.com",
            password=self.inspector_password,
            role=User.Role.INSPECTOR,
            is_active=True,
        )
        self.inspector_other = User.objects.create_user(
            username="dash_insp_other",
            email="insp_other@example.com",
            password=self.inspector_password,
            role=User.Role.INSPECTOR,
            is_active=True,
        )
        self.inspector_inactive = User.objects.create_user(
            username="dash_insp_inactive",
            email="insp_inactive@example.com",
            password=self.inspector_password,
            role=User.Role.INSPECTOR,
            is_active=False,
        )
        self.login_url = reverse("login")
        self.stats_url = reverse("dashboard_stats")

    def _authenticate(self, username, password):
        res = self.client.post(
            self.login_url,
            {"username": username, "password": password},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")

    def test_unauthenticated_rejected(self):
        res = self.client.get(self.stats_url)
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_empty_data_for_admin_and_inspector(self):
        self._authenticate(self.admin.username, self.admin_password)
        admin_res = self.client.get(self.stats_url)
        self.assertEqual(admin_res.status_code, status.HTTP_200_OK)
        self.assertEqual(admin_res.data["role"], "ADMIN")
        self.assertEqual(admin_res.data["total_damages"], 0)
        self.assertEqual(admin_res.data["unassigned_damages"], 0)
        self.assertEqual(admin_res.data["by_status"]["PENDING"], 0)
        self.assertEqual(admin_res.data["by_severity"]["LOW"], 0)
        self.assertEqual(admin_res.data["by_damage_type"]["POTHOLE"], 0)
        self.assertEqual(admin_res.data["by_detection_source"]["MANUAL"], 0)
        self.assertEqual(
            admin_res.data["inspectors"],
            {"total": 3, "active": 2, "inactive": 1},
        )
        self.assertEqual(admin_res.data["recent_damages"], [])

        self._authenticate(self.inspector_active.username, self.inspector_password)
        insp_res = self.client.get(self.stats_url)
        self.assertEqual(insp_res.status_code, status.HTTP_200_OK)
        self.assertEqual(insp_res.data["role"], "INSPECTOR")
        self.assertEqual(insp_res.data["total_damages"], 0)
        self.assertEqual(insp_res.data["reported_count"], 0)
        self.assertEqual(insp_res.data["assigned_count"], 0)
        self.assertEqual(insp_res.data["pending_editable_count"], 0)
        self.assertEqual(insp_res.data["recent_damages"], [])

    def test_admin_stats_and_recent_limit(self):
        for i in range(6):
            Damage.objects.create(
                reported_by=self.inspector_active,
                assigned_to=self.inspector_active if i < 2 else None,
                damage_type=(
                    Damage.DamageType.POTHOLE
                    if i % 2 == 0
                    else Damage.DamageType.SIGNIFICANT_CRACK
                ),
                severity=(
                    Damage.Severity.HIGH if i < 3 else Damage.Severity.LOW
                ),
                status=(
                    Damage.Status.PENDING if i < 4 else Damage.Status.VERIFIED
                ),
                detection_source=(
                    Damage.DetectionSource.AI_MODEL
                    if i < 2
                    else Damage.DetectionSource.MANUAL
                ),
                location_name=f"Road {i}",
            )

        self._authenticate(self.admin.username, self.admin_password)
        res = self.client.get(self.stats_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["total_damages"], 6)
        self.assertEqual(res.data["unassigned_damages"], 4)
        self.assertEqual(res.data["by_status"]["PENDING"], 4)
        self.assertEqual(res.data["by_status"]["VERIFIED"], 2)
        self.assertEqual(res.data["by_severity"]["HIGH"], 3)
        self.assertEqual(res.data["by_severity"]["LOW"], 3)
        self.assertEqual(res.data["by_damage_type"]["POTHOLE"], 3)
        self.assertEqual(res.data["by_damage_type"]["SIGNIFICANT_CRACK"], 3)
        self.assertEqual(res.data["by_detection_source"]["AI_MODEL"], 2)
        self.assertEqual(res.data["by_detection_source"]["MANUAL"], 4)
        self.assertEqual(
            res.data["inspectors"],
            {"total": 3, "active": 2, "inactive": 1},
        )
        self.assertEqual(len(res.data["recent_damages"]), 5)
        self.assertEqual(res.data["recent_damages"][0]["location_name"], "Road 5")

    def test_inspector_scoping_and_no_double_counting_on_overlap(self):
        # 1. Reported by active inspector, unassigned (PENDING -> editable)
        Damage.objects.create(
            reported_by=self.inspector_active,
            damage_type=Damage.DamageType.POTHOLE,
            severity=Damage.Severity.MEDIUM,
            status=Damage.Status.PENDING,
            location_name="Own Pending",
        )
        # 2. Reported by active inspector AND assigned to active inspector (VERIFIED -> not editable)
        Damage.objects.create(
            reported_by=self.inspector_active,
            assigned_to=self.inspector_active,
            damage_type=Damage.DamageType.SIGNIFICANT_CRACK,
            severity=Damage.Severity.HIGH,
            status=Damage.Status.VERIFIED,
            location_name="Overlap Record",
        )
        # 3. Reported by other inspector, assigned to active inspector
        Damage.objects.create(
            reported_by=self.inspector_other,
            assigned_to=self.inspector_active,
            damage_type=Damage.DamageType.POTHOLE,
            severity=Damage.Severity.CRITICAL,
            status=Damage.Status.PENDING,
            location_name="Assigned From Other",
        )
        # 4. Reported by other inspector, unassigned (must be excluded)
        Damage.objects.create(
            reported_by=self.inspector_other,
            damage_type=Damage.DamageType.POTHOLE,
            severity=Damage.Severity.LOW,
            status=Damage.Status.PENDING,
            location_name="Other Private",
        )

        self._authenticate(self.inspector_active.username, self.inspector_password)
        res = self.client.get(self.stats_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["role"], "INSPECTOR")
        # 3 unique accessible records (record 2 is NOT double-counted)
        self.assertEqual(res.data["total_damages"], 3)
        self.assertEqual(res.data["reported_count"], 2)
        self.assertEqual(res.data["assigned_count"], 2)
        # Only record 1 is both reported_by=inspector_active and PENDING
        self.assertEqual(res.data["pending_editable_count"], 1)
        self.assertEqual(res.data["by_status"]["PENDING"], 2)
        self.assertEqual(res.data["by_status"]["VERIFIED"], 1)
        self.assertEqual(res.data["by_severity"]["CRITICAL"], 1)
        self.assertEqual(res.data["by_damage_type"]["POTHOLE"], 2)
        self.assertEqual(res.data["by_damage_type"]["SIGNIFICANT_CRACK"], 1)
        recent_locations = [item["location_name"] for item in res.data["recent_damages"]]
        self.assertNotIn("Other Private", recent_locations)
