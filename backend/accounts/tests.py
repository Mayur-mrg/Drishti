from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

User = get_user_model()


class AuthMeEndpointTests(APITestCase):
    def setUp(self):
        self.admin_password = "TestAdminPassword!123"
        self.admin_user = User.objects.create_superuser(
            username="test_admin",
            email="admin@example.com",
            password=self.admin_password,
            first_name="Admin",
            last_name="User",
        )
        self.login_url = reverse("login")
        self.me_url = reverse("current_user")

    def test_me_requires_authentication(self):
        response = self.client.get(self.me_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_and_me_returns_admin_user_details(self):
        login_response = self.client.post(
            self.login_url,
            {"username": self.admin_user.username, "password": self.admin_password},
            format="json",
        )
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)
        access_token = login_response.data.get("access")
        self.assertTrue(access_token)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
        me_response = self.client.get(self.me_url)

        self.assertEqual(me_response.status_code, status.HTTP_200_OK)
        self.assertEqual(me_response.data["id"], self.admin_user.id)
        self.assertEqual(me_response.data["username"], "test_admin")
        self.assertEqual(me_response.data["email"], "admin@example.com")
        self.assertEqual(me_response.data["first_name"], "Admin")
        self.assertEqual(me_response.data["last_name"], "User")
        self.assertEqual(me_response.data["role"], User.Role.ADMIN)


class InspectorManagementTests(APITestCase):
    def setUp(self):
        self.admin_password = "AdminPassword!123"
        self.admin_user = User.objects.create_superuser(
            username="admin_mgr",
            email="admin_mgr@example.com",
            password=self.admin_password,
        )
        self.inspector_password = "InspectorPassword!123"
        self.inspector_user = User.objects.create_user(
            username="inspector_one",
            email="insp1@example.com",
            password=self.inspector_password,
            first_name="Insp",
            last_name="One",
            role=User.Role.INSPECTOR,
        )
        self.login_url = reverse("login")
        self.inspectors_url = reverse("inspector_list_create")

    def _authenticate(self, username, password):
        res = self.client.post(
            self.login_url,
            {"username": username, "password": password},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")

    def test_admin_can_create_inspector(self):
        self._authenticate(self.admin_user.username, self.admin_password)
        payload = {
            "username": "inspector_two",
            "email": "insp2@example.com",
            "first_name": "Insp",
            "last_name": "Two",
            "password": "StrongInspector!123",
            "role": User.Role.ADMIN,  # Must be ignored; always INSPECTOR
        }
        response = self.client.post(self.inspectors_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["username"], "inspector_two")
        self.assertEqual(response.data["role"], User.Role.INSPECTOR)
        self.assertTrue(response.data["is_active"])
        self.assertNotIn("password", response.data)

    def test_duplicate_username_rejected(self):
        self._authenticate(self.admin_user.username, self.admin_password)
        response = self.client.post(
            self.inspectors_url,
            {
                "username": self.inspector_user.username,
                "email": "dup@example.com",
                "password": "StrongInspector!123",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)

    def test_invalid_payload_rejected(self):
        self._authenticate(self.admin_user.username, self.admin_password)
        response = self.client.post(
            self.inspectors_url,
            {"username": "   ", "password": "123"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_can_list_only_inspectors(self):
        self._authenticate(self.admin_user.username, self.admin_password)
        response = self.client.get(self.inspectors_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        usernames = [item["username"] for item in response.data]
        self.assertIn(self.inspector_user.username, usernames)
        self.assertNotIn(self.admin_user.username, usernames)

    def test_unauthorized_inspector_access_forbidden(self):
        # Unauthenticated
        self.assertEqual(
            self.client.get(self.inspectors_url).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # Authenticated as Inspector
        self._authenticate(self.inspector_user.username, self.inspector_password)
        self.assertEqual(
            self.client.get(self.inspectors_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                self.inspectors_url,
                {"username": "new_insp", "password": "StrongInspector!123"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        status_url = reverse(
            "inspector_status_update", kwargs={"pk": self.inspector_user.pk}
        )
        self.assertEqual(
            self.client.patch(
                status_url, {"is_active": False}, format="json"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_can_deactivate_and_activate_inspector(self):
        self._authenticate(self.admin_user.username, self.admin_password)
        status_url = reverse(
            "inspector_status_update", kwargs={"pk": self.inspector_user.pk}
        )

        # Deactivate
        deactivate_res = self.client.patch(
            status_url, {"is_active": False}, format="json"
        )
        self.assertEqual(deactivate_res.status_code, status.HTTP_200_OK)
        self.assertFalse(deactivate_res.data["is_active"])
        self.inspector_user.refresh_from_db()
        self.assertFalse(self.inspector_user.is_active)

        # Deactivated inspector cannot log in
        self.client.credentials()
        blocked_login = self.client.post(
            self.login_url,
            {
                "username": self.inspector_user.username,
                "password": self.inspector_password,
            },
            format="json",
        )
        self.assertEqual(blocked_login.status_code, status.HTTP_401_UNAUTHORIZED)

        # Reactivate
        self._authenticate(self.admin_user.username, self.admin_password)
        activate_res = self.client.patch(
            status_url, {"is_active": True}, format="json"
        )
        self.assertEqual(activate_res.status_code, status.HTTP_200_OK)
        self.assertTrue(activate_res.data["is_active"])
        self.inspector_user.refresh_from_db()
        self.assertTrue(self.inspector_user.is_active)

    def test_cannot_toggle_non_inspector_via_inspector_status_endpoint(self):
        self._authenticate(self.admin_user.username, self.admin_password)
        admin_status_url = reverse(
            "inspector_status_update", kwargs={"pk": self.admin_user.pk}
        )
        response = self.client.patch(
            admin_status_url, {"is_active": False}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
