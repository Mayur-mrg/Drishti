from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Damage

User = get_user_model()


class DamageModelTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="dmg_admin",
            email="dmg_admin@example.com",
            password="AdminPassword!123",
        )
        self.inspector = User.objects.create_user(
            username="dmg_inspector",
            email="dmg_inspector@example.com",
            password="InspectorPassword!123",
            role=User.Role.INSPECTOR,
        )

    def test_create_damage_with_defaults_and_choices(self):
        damage = Damage(
            reported_by=self.inspector,
            assigned_to=self.inspector,
            reviewed_by=self.admin,
            damage_type=Damage.DamageType.POTHOLE,
            severity=Damage.Severity.HIGH,
            location_name="NH-44 KM 12",
            description="Deep pothole near shoulder",
            latitude=Decimal("28.613900"),
            longitude=Decimal("77.209000"),
            ai_confidence=0.92,
            detection_source=Damage.DetectionSource.AI_MODEL,
        )
        damage.full_clean()
        damage.save()

        self.assertEqual(damage.status, Damage.Status.PENDING)
        self.assertEqual(damage.damage_type, Damage.DamageType.POTHOLE)
        self.assertEqual(damage.severity, Damage.Severity.HIGH)
        self.assertIsNotNone(damage.created_at)
        self.assertIsNotNone(damage.updated_at)
        self.assertIn("Pothole", str(damage))

    def test_all_required_choices_exist(self):
        self.assertEqual(
            set(Damage.DamageType.values),
            {"POTHOLE", "SIGNIFICANT_CRACK"},
        )
        self.assertEqual(
            set(Damage.Severity.values),
            {"LOW", "MEDIUM", "HIGH", "CRITICAL"},
        )
        self.assertEqual(
            set(Damage.Status.values),
            {
                "PENDING",
                "UNDER_REVIEW",
                "VERIFIED",
                "REJECTED",
                "REPAIR_IN_PROGRESS",
                "REPAIRED",
            },
        )

    def test_ai_confidence_range_validation(self):
        damage = Damage(
            reported_by=self.inspector,
            damage_type=Damage.DamageType.SIGNIFICANT_CRACK,
            severity=Damage.Severity.MEDIUM,
            location_name="Ring Road Sector 5",
            ai_confidence=1.25,
        )
        with self.assertRaises(ValidationError) as ctx:
            damage.full_clean()
        self.assertIn("ai_confidence", ctx.exception.message_dict)

    def test_partial_gps_coordinates_rejected(self):
        damage = Damage(
            reported_by=self.inspector,
            damage_type=Damage.DamageType.POTHOLE,
            severity=Damage.Severity.LOW,
            location_name="MG Road",
            latitude=Decimal("12.971600"),
        )
        with self.assertRaises(ValidationError) as ctx:
            damage.full_clean()
        self.assertIn("latitude", ctx.exception.message_dict)
        self.assertIn("longitude", ctx.exception.message_dict)

    def test_assigned_to_must_be_inspector(self):
        damage = Damage(
            reported_by=self.inspector,
            assigned_to=self.admin,
            damage_type=Damage.DamageType.POTHOLE,
            severity=Damage.Severity.CRITICAL,
            location_name="Station Flyover",
        )
        with self.assertRaises(ValidationError) as ctx:
            damage.full_clean()
        self.assertIn("assigned_to", ctx.exception.message_dict)

    def test_reviewed_by_must_be_admin(self):
        damage = Damage(
            reported_by=self.inspector,
            reviewed_by=self.inspector,
            damage_type=Damage.DamageType.SIGNIFICANT_CRACK,
            severity=Damage.Severity.HIGH,
            location_name="Bypass Bridge",
        )
        with self.assertRaises(ValidationError) as ctx:
            damage.full_clean()
        self.assertIn("reviewed_by", ctx.exception.message_dict)


class DamageAPITests(APITestCase):
    def setUp(self):
        self.admin_password = "AdminPassword!123"
        self.admin = User.objects.create_superuser(
            username="api_admin",
            email="api_admin@example.com",
            password=self.admin_password,
        )
        self.inspector_password = "InspectorPassword!123"
        self.inspector_one = User.objects.create_user(
            username="api_insp1",
            email="api_insp1@example.com",
            password=self.inspector_password,
            role=User.Role.INSPECTOR,
        )
        self.inspector_two = User.objects.create_user(
            username="api_insp2",
            email="api_insp2@example.com",
            password=self.inspector_password,
            role=User.Role.INSPECTOR,
        )
        self.login_url = reverse("login")
        self.list_url = reverse("damage_list_create")

        self.damage_one = Damage.objects.create(
            reported_by=self.inspector_one,
            damage_type=Damage.DamageType.POTHOLE,
            severity=Damage.Severity.HIGH,
            location_name="NH-44 KM 10",
            description="Large pothole",
        )
        self.damage_two = Damage.objects.create(
            reported_by=self.inspector_two,
            damage_type=Damage.DamageType.SIGNIFICANT_CRACK,
            severity=Damage.Severity.MEDIUM,
            location_name="Ring Road KM 4",
        )

    def _authenticate(self, username, password):
        res = self.client.post(
            self.login_url,
            {"username": username, "password": password},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")

    def test_unauthenticated_requests_rejected(self):
        detail_url = reverse("damage_detail", kwargs={"pk": self.damage_one.pk})
        assign_url = reverse("damage_assign", kwargs={"pk": self.damage_one.pk})
        status_url = reverse("damage_status", kwargs={"pk": self.damage_one.pk})

        self.assertEqual(self.client.get(self.list_url).status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.client.post(self.list_url, {}).status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.client.patch(assign_url, {}).status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.client.patch(status_url, {}).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_inspector_create_and_list_own_or_assigned(self):
        self._authenticate(self.inspector_one.username, self.inspector_password)

        # Create
        create_res = self.client.post(
            self.list_url,
            {
                "damage_type": Damage.DamageType.POTHOLE,
                "severity": Damage.Severity.CRITICAL,
                "location_name": "Station Road",
                "description": "Deep crater",
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_res.data["status"], Damage.Status.PENDING)
        self.assertEqual(create_res.data["reported_by"], self.inspector_one.id)

        # List excludes inspector_two's unassigned damage
        list_res = self.client.get(self.list_url)
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        ids = {item["id"] for item in list_res.data}
        self.assertIn(self.damage_one.id, ids)
        self.assertNotIn(self.damage_two.id, ids)

        # Assign damage_two to inspector_one -> now visible
        self.damage_two.assigned_to = self.inspector_one
        self.damage_two.save(update_fields=["assigned_to"])
        list_res_after = self.client.get(self.list_url)
        ids_after = {item["id"] for item in list_res_after.data}
        self.assertIn(self.damage_two.id, ids_after)

    def test_inspector_edit_pending_only_and_cannot_delete_or_verify(self):
        self._authenticate(self.inspector_one.username, self.inspector_password)
        detail_one = reverse("damage_detail", kwargs={"pk": self.damage_one.pk})
        detail_two = reverse("damage_detail", kwargs={"pk": self.damage_two.pk})
        assign_url = reverse("damage_assign", kwargs={"pk": self.damage_one.pk})
        status_url = reverse("damage_status", kwargs={"pk": self.damage_one.pk})

        # Can edit own PENDING record
        patch_res = self.client.patch(
            detail_one, {"location_name": "NH-44 KM 11"}, format="json"
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data["location_name"], "NH-44 KM 11")

        # Cannot edit another inspector's record
        self.assertEqual(
            self.client.patch(detail_two, {"location_name": "X"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Cannot delete, assign, or change status
        self.assertEqual(self.client.delete(detail_one).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.patch(assign_url, {"assigned_to": self.inspector_one.id}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(status_url, {"status": Damage.Status.VERIFIED}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Once status is no longer PENDING, inspector cannot edit own record
        self.damage_one.status = Damage.Status.VERIFIED
        self.damage_one.save(update_fields=["status"])
        self.assertEqual(
            self.client.patch(detail_one, {"location_name": "Y"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_list_filter_assign_and_delete(self):
        self._authenticate(self.admin.username, self.admin_password)

        # List all + filter
        all_res = self.client.get(self.list_url)
        self.assertEqual(all_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(all_res.data), 2)

        filtered_res = self.client.get(f"{self.list_url}?damage_type=POTHOLE")
        self.assertEqual(len(filtered_res.data), 1)
        self.assertEqual(filtered_res.data[0]["id"], self.damage_one.id)

        # Assign inspector
        assign_url = reverse("damage_assign", kwargs={"pk": self.damage_one.pk})
        assign_res = self.client.patch(
            assign_url, {"assigned_to": self.inspector_two.id}, format="json"
        )
        self.assertEqual(assign_res.status_code, status.HTTP_200_OK)
        self.assertEqual(assign_res.data["assigned_to"], self.inspector_two.id)

        # Cannot assign an Admin user
        bad_assign = self.client.patch(
            assign_url, {"assigned_to": self.admin.id}, format="json"
        )
        self.assertEqual(bad_assign.status_code, status.HTTP_400_BAD_REQUEST)

        # Admin can delete
        detail_two = reverse("damage_detail", kwargs={"pk": self.damage_two.pk})
        self.assertEqual(self.client.delete(detail_two).status_code, status.HTTP_204_NO_CONTENT)

    def test_admin_status_workflow_and_invalid_transitions(self):
        self._authenticate(self.admin.username, self.admin_password)
        status_url = reverse("damage_status", kwargs={"pk": self.damage_one.pk})

        # Invalid jump PENDING -> REPAIRED
        bad_jump = self.client.patch(
            status_url, {"status": Damage.Status.REPAIRED}, format="json"
        )
        self.assertEqual(bad_jump.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid workflow: PENDING -> UNDER_REVIEW -> VERIFIED -> REPAIR_IN_PROGRESS -> REPAIRED
        for next_status in (
            Damage.Status.UNDER_REVIEW,
            Damage.Status.VERIFIED,
            Damage.Status.REPAIR_IN_PROGRESS,
            Damage.Status.REPAIRED,
        ):
            res = self.client.patch(
                status_url,
                {"status": next_status, "review_notes": f"Moved to {next_status}"},
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_200_OK)
            self.assertEqual(res.data["status"], next_status)
            self.assertEqual(res.data["reviewed_by"], self.admin.id)

        # Terminal state REPAIRED cannot transition further
        terminal_res = self.client.patch(
            status_url, {"status": Damage.Status.PENDING}, format="json"
        )
        self.assertEqual(terminal_res.status_code, status.HTTP_400_BAD_REQUEST)
