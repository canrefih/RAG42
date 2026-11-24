from django.test import TestCase
from .models import User
from unittest.mock import patch
from django.test import Client, SimpleTestCase
from .permissions import can_read, readable_documents

# Create your tests here.


faux_jeton = {
    "userinfo": {
        "given_name": "Antoine",
        "family_name": "Lubrano",
        "oid": "11111111-1111-1111-1111-111111111111",
        "tid": "22222222-2222-2222-2222-222222222222",
        "email": "anto@example.com",
    },
}

document_restreint = {
    "access_scope": "restricted",
    "owner": "bob",
    "allowed": ["engineering", "george"],
}

document_all = {
    "access_scope": "all",
    "owner": "bob",
    "allowed": [],
}


document_engineering = {
    "access_scope": "restricted",
    "owner": "bob",
    "allowed": ["engineering"],
}

document_sales = {
    "access_scope": "restricted",
    "owner": "bob",
    "allowed": ["sales"],
}


class MeViewTests(TestCase):
    def test_anonymous_user(self):
        response = self.client.get("/api/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"authenticated": False})

    def test_authenticated_user(self):
        user = User.objects.create_user(username="anto",
                                        first_name="Antoine",
                                        last_name="Lubrano",
                                         password="1234mdp")
        self.client.force_login(user)
        response = self.client.get("/api/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"authenticated": True,
                                           "username": "anto",
                                           "name": "Antoine Lubrano"})

    def test_csrf_cookie_is_set(self):
        response = self.client.get("/api/me/")
        self.assertIn("csrftoken", response.cookies)

class LogoutViewTests(TestCase):
    def test_logout(self):
        user = User.objects.create_user(username="anto", password="1234mdp")
        self.client.force_login(user)
        response = self.client.post("/api/auth/logout/")
        self.assertEqual(response.status_code, 200)
        response = self.client.get("/api/me/")
        self.assertEqual(response.json(), {"authenticated": False})

    def test_logout_get_not_allowed(self):
        response = self.client.get("/api/auth/logout/")
        self.assertEqual(response.status_code, 405)

    def test_logout_without_csrf_tokent_is_refused(self):
        client = Client(enforce_csrf_checks=True)
        user = User.objects.create_user(username="anto", password="1234mdp")
        client.force_login(user)
        response = client.post("/api/auth/logout/")
        self.assertEqual(response.status_code, 403)

    def test_logout_with_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        user = User.objects.create_user(username="anto", password="1234mdp")
        client.force_login(user)
        client.get("/api/me/")
        token = client.cookies["csrftoken"].value
        response = client.post(
            "/api/auth/logout/",
            headers={"X-CSRFToken": token}
        )
        self.assertEqual(response.status_code, 200)




class CallbackViewTests(TestCase):
    def test_cancelled_login(self):
        response = self.client.get("/api/auth/callback/?error=access_denied")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/?login_error=1")

    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_first_login_create_user(self, fake_authorize):
        fake_authorize.return_value = faux_jeton
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(User.objects.count(), 1)
        response = self.client.get("/api/me/")
        self.assertEqual(response.json()["authenticated"], True)
        self.assertEqual(response.json()["name"], "Antoine Lubrano")

    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_returning_user_not_duplicated(self, fake_authorize):
        User.objects.create_user(
            username="anto",
            microsoft_oid="11111111-1111-1111-1111-111111111111"
        )
        fake_authorize.return_value = faux_jeton
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(User.objects.count(), 1)
        response = self.client.get("/api/me/")
        self.assertEqual(response.json()["username"], "anto")
        self.assertEqual(response.json()["name"], "Antoine Lubrano")


class CanReadTest(SimpleTestCase):
    def test_owner_can_read(self):
        self.assertEqual(can_read(document_restreint, "bob", []), True)

    def test_scope_restricted(self):
        self.assertEqual(can_read(document_restreint, "alice", []), False)

    def test_allowed_can_read(self):
        self.assertEqual(can_read(document_restreint, "anto", ["engineering"]), True)

    def test_allowed_restricted(self):
        self.assertEqual(can_read(document_restreint, "george", ["RH"]), True)

    def test_document_for_all(self):
        document_public = {"access_scope": "all", "owner": "bob", "allowed": []}
        self.assertEqual(can_read(document_public, "Marie", []), True)

    def test_multiple_department(self):
        self.assertEqual(can_read(document_restreint, "julie", ["RH", "engineering"]), True)

    def test_documents_engineering(self):
        documents = [document_all, document_sales, document_engineering]
        self.assertEqual(
            readable_documents(documents, "alice", ["engineering"]),
            [document_all, document_engineering],
        )

    def test_documents_sales(self):
        documents = [document_all, document_sales, document_engineering]
        self.assertEqual(
            readable_documents(documents, "alice", ["sales"]),
            [document_all, document_sales],
        )
