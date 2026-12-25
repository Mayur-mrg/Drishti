from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from damages.models import Damage

from .models import Inspection

User = get_user_model()


class InspectionModelTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="insp_model_admin",
            email="insp_model_admin@example.com",
            password="AdminPassword!123",
        )
        self.inspector = User.objects.create_user(
            username="insp_model_user",
            email="insp_model_user@example.com",
            password="InspectorPassword!123",
            role=User.Role.INSPECTOR,
        )
        self.damage = Damage.objects.create(
            reported_by=self.inspector,
            damage_type=Damage.DamageType.POTHOLE,
            severity=Damage.Severity.HIGH,
            location_name="NH-44 KM 20",
        )

    def test_create_inspection_defaults_and_auto_inspected_at(self):
        inspection = Inspection(
            damage=self.damage,
            inspector=self.inspector,
            assigned_by=self.admin,
            findings="Initial check",
        )
        inspection.full_clean()
        inspection.save()

        self.assertEqual(inspection.status, Inspection.Status.SCHEDULED)
        self.assertIsNone(inspection.inspected_at)

        inspection.status = Inspection.Status.COMPLETED
        inspection.save()
        self.assertIsNotNone(inspection.inspected_at)

    def test_role_validation_for_inspector_and_assigned_by(self):
        bad_inspector = Inspection(
            damage=self.damage,
            inspector=self.admin,
        )
        with self.assertRaises(ValidationError) as ctx1:
            bad_inspector.full_clean()
        self.assertIn("inspector", ctx1.exception.message_dict)

        bad_assigner = Inspection(
            damage=self.damage,
            inspector=self.inspector,
            assigned_by=self.inspector,
        )
        with self.assertRaises(ValidationError) as ctx2:
            bad_assigner.full_clean()
        self.assertIn("assigned_by", ctx2.exception.message_dict)

    def test_damage_protected_when_inspection_exists(self):
        Inspection.objects.create(damage=self.damage, inspector=self.inspector)
        with self.assertRaises(ProtectedError):
            self.damage.delete()


class InspectionAPITests(APITestCase):
    def setUp(self):
        self.admin_password = "AdminPassword!123"
        self.admin = User.objects.create_superuser(
            username="insp_api_admin",
            email="insp_api_admin@example.com",
            password=self.admin_password,
        )
        self.inspector_password = "InspectorPassword!123"
        self.inspector_one = User.objects.create_user(
            username="insp_api_1",
            email="insp_api_1@example.com",
            password=self.inspector_password,
            role=User.Role.INSPECTOR,
        )
        self.inspector_two = User.objects.create_user(
            username="insp_api_2",
            email="insp_api_2@example.com",
            password=self.inspector_password,
            role=User.Role.INSPECTOR,
        )
        self.damage_one = Damage.objects.create(
            reported_by=self.inspector_one,
            damage_type=Damage.DamageType.POTHOLE,
            severity=Damage.Severity.HIGH,
            location_name="MG Road",
        )
        self.damage_two = Damage.objects.create(
            reported_by=self.inspector_two,
            damage_type=Damage.DamageType.SIGNIFICANT_CRACK,
            severity=Damage.Severity.MEDIUM,
            location_name="Bypass Road",
        )
        self.login_url = reverse("login")
        self.list_url = reverse("inspection_list_create")

    def _authenticate(self, username, password):
        res = self.client.post(
            self.login_url,
            {"username": username, "password": password},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")

    def test_unauthenticated_rejected(self):
        self.assertEqual(
            self.client.get(self.list_url).status_code, status.HTTP_401_UNAUTHORIZED
        )
        self.assertEqual(
            self.client.post(self.list_url, {}).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_admin_create_assign_filter_and_delete(self):
        self._authenticate(self.admin.username, self.admin_password)

        # Cannot assign non-inspector
        bad_res = self.client.post(
            self.list_url,
            {"damage": self.damage_one.id, "inspector": self.admin.id},
            format="json",
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid Admin creation
        create_res = self.client.post(
            self.list_url,
            {
                "damage": self.damage_one.id,
                "inspector": self.inspector_one.id,
                "findings": "Scheduled check",
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_res.data["assigned_by"], self.admin.id)
        self.assertEqual(create_res.data["status"], Inspection.Status.SCHEDULED)
        insp_id = create_res.data["id"]

        # Reassign & cancel via detail
        detail_url = reverse("inspection_detail", kwargs={"pk": insp_id})
        patch_res = self.client.patch(
            detail_url,
            {
                "inspector": self.inspector_two.id,
                "status": Inspection.Status.CANCELLED,
            },
            format="json",
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data["inspector"], self.inspector_two.id)
        self.assertEqual(patch_res.data["status"], Inspection.Status.CANCELLED)

        # Terminal CANCELLED cannot transition
        bad_transition = self.client.patch(
            detail_url, {"status": Inspection.Status.IN_PROGRESS}, format="json"
        )
        self.assertEqual(bad_transition.status_code, status.HTTP_400_BAD_REQUEST)

        # Admin can delete
        self.assertEqual(
            self.client.delete(detail_url).status_code, status.HTTP_204_NO_CONTENT
        )

    def test_inspector_create_workflow_protected_fields_and_delete_blocked(self):
        self._authenticate(self.inspector_one.username, self.inspector_password)

        # Cannot create for unrelated damage_two
        forbidden_create = self.client.post(
            self.list_url,
            {"damage": self.damage_two.id, "findings": "Unauthorized"},
            format="json",
        )
        self.assertEqual(forbidden_create.status_code, status.HTTP_400_BAD_REQUEST)

        # Create for own damage_one (inspector forced to self, assigned_by None)
        create_res = self.client.post(
            self.list_url,
            {
                "damage": self.damage_one.id,
                "inspector": self.inspector_two.id,  # Ignored
                "findings": "On site",
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_res.data["inspector"], self.inspector_one.id)
        self.assertIsNone(create_res.data["assigned_by"])
        insp_id = create_res.data["id"]
        detail_url = reverse("inspection_detail", kwargs={"pk": insp_id})

        # Cannot delete
        self.assertEqual(
            self.client.delete(detail_url).status_code, status.HTTP_403_FORBIDDEN
        )

        # Cannot cancel
        cancel_res = self.client.patch(
            detail_url, {"status": Inspection.Status.CANCELLED}, format="json"
        )
        self.assertEqual(cancel_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Protected fields (inspector, assigned_by) are ignored on update
        prog_res = self.client.patch(
            detail_url,
            {
                "status": Inspection.Status.IN_PROGRESS,
                "inspector": self.inspector_two.id,
                "assigned_by": self.admin.id,
                "findings": "Measuring depth",
            },
            format="json",
        )
        self.assertEqual(prog_res.status_code, status.HTTP_200_OK)
        self.assertEqual(prog_res.data["status"], Inspection.Status.IN_PROGRESS)
        self.assertEqual(prog_res.data["inspector"], self.inspector_one.id)
        self.assertIsNone(prog_res.data["assigned_by"])

        # Complete -> inspected_at auto-populated
        comp_res = self.client.patch(
            detail_url,
            {
                "status": Inspection.Status.COMPLETED,
                "recommended_action": "Patch asphalt",
            },
            format="json",
        )
        self.assertEqual(comp_res.status_code, status.HTTP_200_OK)
        self.assertEqual(comp_res.data["status"], Inspection.Status.COMPLETED)
        self.assertIsNotNone(comp_res.data["inspected_at"])

        # Cannot edit once COMPLETED
        locked_res = self.client.patch(
            detail_url, {"findings": "Late edit"}, format="json"
        )
        self.assertEqual(locked_res.status_code, status.HTTP_403_FORBIDDEN)

    def test_damage_inspection_history_and_scoping(self):
        Inspection.objects.create(
            damage=self.damage_one,
            inspector=self.inspector_one,
            assigned_by=self.admin,
            findings="First visit",
        )
        Inspection.objects.create(
            damage=self.damage_one,
            inspector=self.inspector_one,
            assigned_by=self.admin,
            findings="Follow-up visit",
        )

        history_url = reverse(
            "damage_inspection_history", kwargs={"damage_id": self.damage_one.id}
        )

        # Unrelated inspector_two cannot view history for damage_one
        self._authenticate(self.inspector_two.username, self.inspector_password)
        self.assertEqual(
            self.client.get(history_url).status_code, status.HTTP_403_FORBIDDEN
        )

        # Owning inspector_one can view chronological history
        self._authenticate(self.inspector_one.username, self.inspector_password)
        insp_res = self.client.get(history_url)
        self.assertEqual(insp_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(insp_res.data), 2)
        self.assertEqual(insp_res.data[0]["findings"], "Follow-up visit")
