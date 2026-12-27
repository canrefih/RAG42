from django.test import TestCase
from .models import User, Company, AdminLog, Department
from io import StringIO
from unittest.mock import patch
from django.core.management import call_command
from django.core.management.base import CommandError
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

# Microsoft does not always send an email: these tokens have NO "email" key
jeton_sans_email_1 = {
    "userinfo": {
        "given_name": "Bob",
        "family_name": "Martin",
        "oid": "33333333-3333-3333-3333-333333333333",
        "tid": "22222222-2222-2222-2222-222222222222",
    },
}

jeton_sans_email_2 = {
    "userinfo": {
        "given_name": "Carla",
        "family_name": "Rossi",
        "oid": "44444444-4444-4444-4444-444444444444",
        "tid": "22222222-2222-2222-2222-222222222222",
    },
}

jeton_autre_entreprise = {
    "userinfo": {
        "given_name": "Titoine",
        "family_name": "Sbaraglione",
        "oid": "55555555-5555-5555-5555-555555555555",
        "tid": "99999999-9999-9999-9999-999999999999",
        "email": "anto@example.com",
    },
}

document_restreint = {
    "access_scope": "restricted",
    "owner": "bob",
    "allowed": ["engineering", "george"],
    "min_level": 1,
}

document_all = {
    "access_scope": "all",
    "owner": "bob",
    "allowed": [],
    "min_level": 1,
}


document_engineering = {
    "access_scope": "restricted",
    "owner": "bob",
    "allowed": ["engineering"],
    "min_level": 1,
}

document_sales = {
    "access_scope": "restricted",
    "owner": "bob",
    "allowed": ["sales"],
    "min_level": 1,
}

document_rh = {
    "access_scope": "restricted",
    "owner": "bob",
    "allowed": ["rh"],
    "min_level": 2,
}

# /api/me/ : who is connected?
class MeViewTests(TestCase):
    # A visitor is told they are not logged in.
    def test_anonymous_user(self):
        response = self.client.get("/api/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"authenticated": False})

    # A logged-in user gets their username and full name.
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

    # The CSRF cookie is sent, the frontend needs it for every POST.
    def test_csrf_cookie_is_set(self):
        response = self.client.get("/api/me/")
        self.assertIn("csrftoken", response.cookies)


# Logging out.
class LogoutViewTests(TestCase):
    # After logout, the user is really disconnected.
    def test_logout(self):
        user = User.objects.create_user(username="anto", password="1234mdp")
        self.client.force_login(user)
        response = self.client.post("/api/auth/logout/")
        self.assertEqual(response.status_code, 200)
        response = self.client.get("/api/me/")
        self.assertEqual(response.json(), {"authenticated": False})

    # Logout only accepts POST.
    def test_logout_get_not_allowed(self):
        response = self.client.get("/api/auth/logout/")
        self.assertEqual(response.status_code, 405)

    # Without a CSRF token, logout is refused (protects against malicious sites).
    def test_logout_without_csrf_tokent_is_refused(self):
        client = Client(enforce_csrf_checks=True)
        user = User.objects.create_user(username="anto", password="1234mdp")
        client.force_login(user)
        response = client.post("/api/auth/logout/")
        self.assertEqual(response.status_code, 403)

    # With the CSRF token, logout works.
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


# Return from the Microsoft login page.
class CallbackViewTests(TestCase):
    def setUp(self):
        Company.objects.create(name="RAG42", tenant_id="22222222-2222-2222-2222-222222222222")

    # The user cancelled on the Microsoft page: back to login with an error.
    def test_cancelled_login(self):
        response = self.client.get("/api/auth/callback/?error=access_denied")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/?login_error=1")

    # First Microsoft login: the account is created and logged in.
    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_first_login_create_user(self, fake_authorize):
        fake_authorize.return_value = faux_jeton
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(User.objects.count(), 1)
        response = self.client.get("/api/me/")
        self.assertEqual(response.json()["authenticated"], True)
        self.assertEqual(response.json()["name"], "Antoine Lubrano")

    # Second login: the same account is reused, not duplicated.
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

    # Someone from another company is refused and no account is created.
    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_wrong_tenant_refused(self, fake_authorize):
        fake_authorize.return_value = jeton_autre_entreprise
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response["Location"], "/?login_error=wrong_tenant")
        self.assertEqual(User.objects.count(), 0)


# Who can read which document (role + level + department).
class CanReadTest(SimpleTestCase):
    # The owner reads their own document.
    def test_owner_can_read(self):
        self.assertEqual(can_read(document_restreint, "bob", [], User.Role.EMPLOYEE, User.Level.MEMBER), True)

    # Not owner, not shared, wrong department: refused.
    def test_scope_restricted(self):
        self.assertEqual(can_read(document_restreint, "alice", [], User.Role.EMPLOYEE, User.Level.MEMBER), False)

    # Shared with the department: its members can read.
    def test_allowed_can_read(self):
        self.assertEqual(can_read(document_restreint, "anto", ["engineering"], User.Role.EMPLOYEE, User.Level.MEMBER), True)

    # Shared with one person: they can read whatever their department.
    def test_allowed_restricted(self):
        self.assertEqual(can_read(document_restreint, "george", ["RH"], User.Role.EMPLOYEE, User.Level.MEMBER), True)

    # A document open to the whole company: every employee can read.
    def test_document_for_all(self):
        document_public = {"access_scope": "all", "owner": "bob", "allowed": [], "min_level": 1}
        self.assertEqual(can_read(document_public, "Marie", [], User.Role.EMPLOYEE, User.Level.MEMBER), True)

    # One matching department is enough when a user has several.
    def test_multiple_department(self):
        self.assertEqual(can_read(document_restreint, "julie", ["RH", "engineering"], User.Role.EMPLOYEE, User.Level.MEMBER), True)

    # The list keeps only what an engineering employee may read.
    def test_documents_engineering(self):
        documents = [document_all, document_sales, document_engineering]
        self.assertEqual(
            readable_documents(documents, "alice", ["engineering"], User.Role.EMPLOYEE, User.Level.MEMBER),
            [document_all, document_engineering],
        )

    # The list keeps only what a sales employee may read.
    def test_documents_sales(self):
        documents = [document_all, document_sales, document_engineering]
        self.assertEqual(
            readable_documents(documents, "alice", ["sales"], User.Role.EMPLOYEE, User.Level.MEMBER),
            [document_all, document_sales],
        )

    # A pending account reads nothing, even a document open to all.
    def test_pending_cannot_read_all(self):
        self.assertEqual(can_read(document_all, "alice", [], User.Role.PENDING, User.Level.MEMBER), False)

    # A guest does not read documents open to the whole company.
    def test_guest_cannot_read_all(self):
        self.assertEqual(can_read(document_all, "alice", [], User.Role.GUEST, User.Level.MEMBER), False)

    # A guest reads a document shared with them personally.
    def test_guest_can_read_shared(self):
        self.assertEqual(can_read(document_restreint, "george", [], User.Role.GUEST, User.Level.MEMBER), True)

    # A guest reads the documents of their department.
    def test_guest_can_read_departement(self):
        self.assertEqual(can_read(document_engineering, "alice", ["engineering"], User.Role.GUEST, User.Level.MEMBER), True)

    # HR member (level 1): cannot read an HR manager document (level 2).
    def test_member_cannot_read_manager_document(self):
        self.assertEqual(can_read(document_rh, "alice", ["rh"], User.Role.EMPLOYEE, User.Level.MEMBER), False)

    # HR manager (level 2): can read the same document.
    def test_manager_can_read_manager_document(self):
        self.assertEqual(can_read(document_rh, "alice", ["rh"], User.Role.EMPLOYEE, User.Level.MANAGER), True)

    # Direction reads everything: not owner, not shared, no department.
    def test_direction_can_everything(self):
        self.assertEqual(can_read(document_rh, "big-boss", [], User.Role.EMPLOYEE, User.Level.DIRECTION), True)

    # A pending account reads nothing, even inside the right department.
    def test_pending_cannot_read_departement(self):
        self.assertEqual(can_read(document_engineering, "alice", ["engineering"], User.Role.PENDING, User.Level.MEMBER), False)

    # A guest set to level 3 by mistake must not read everything.
    def test_guest_direction_cannot_read_everything(self):
        self.assertEqual(can_read(document_rh, "alice", [], User.Role.GUEST, User.Level.DIRECTION), False)

    # A sales manager cannot read HR documents: the level alone is not enough.
    def test_manager_cannot_read_other_departement(self):
        self.assertEqual(can_read(document_rh, "alice", ["sales"], User.Role.EMPLOYEE, User.Level.MANAGER), False)


# Sign up with email + password.
class RegisterViwesTests(TestCase):
    # A valid sign up creates the account, with a hashed password.
    def test_create_user_with_password(self):
        response = self.client.post(
            "/api/auth/register/",
            data={"email": "alice@test.ch", "password": "Lausanne-Velo-42!"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="alice@test.ch")
        self.assertNotEqual(user.password, "Lausanne-Velo-42!")
        self.assertTrue(user.password.startswith("pbkdf2_sha256$"))
        self.assertTrue(user.check_password("Lausanne-Velo-42!"))

    # A password made only of digits is refused.
    def test_create_user_with_weak_password(self):
        response = self.client.post(
            "/api/auth/register/",
            data={"email": "alice@test.ch", "password": "12345678"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("This password is entirely numeric.", response.json()["details"])
        self.assertEqual(User.objects.count(), 0)

    # A password too close to the email is refused.
    def test_create_user_with_username_password(self):
        response = self.client.post(
            "/api/auth/register/",
            data={"email": "alice@test.ch", "password": "alice1234"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("The password is too similar to the email.", response.json()["details"])
        self.assertEqual(User.objects.count(), 0)

    # An invalid email is refused.
    def test_create_user_with_not_email(self):
        response = self.client.post(
            "/api/auth/register/",
            data={"email": "alice@test", "password": "Lausanne-Velo-42!"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(User.objects.count(), 0)

    # An email already used is refused, no second account.
    def test_create_user_with_already_mail_use(self):
        User.objects.create_user(username="alice@test.ch", email="alice@test.ch", password="x")
        response = self.client.post(
            "/api/auth/register/",
            data={"email": "alice@test.ch", "password": "Lausanne-Velo-42!"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(User.objects.count(), 1)

    # A body that is not JSON is refused.
    def test_create_user_with_invalid_json(self):
        response = self.client.post(
            "/api/auth/register/",
            data="pas du json",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(User.objects.count(), 0)

    # The password is required.
    def test_create_user_without_password(self):
        response = self.client.post(
            "/api/auth/register/",
            data={"email": "alice@test.ch"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(User.objects.count(), 0)

    # Nobody can make themselves employee or admin when signing up.
    def test_register_cant_choose_role(self):
        response = self.client.post(
            "/api/auth/register/",
            data={"email": "alice@test.ch", "password": "Lausanne-Velo-42!", "role":"employee", "is_admin":True},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="alice@test.ch")
        self.assertEqual(user.role, "pending")
        self.assertEqual(user.is_admin, False)


# Log in with email + password.
class PasswordLoginViewsTest(TestCase):
    # Right email and password: logged in.
    def test_connect_with_email(self):
        User.objects.create_user(username="alice@test.ch", email="alice@test.ch", password="Lausanne-Velo-42!")
        response = self.client.post(
            "/api/auth/password_login/",
            data={"email":"alice@test.ch", "password": "Lausanne-Velo-42!"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.get("/api/me/")
        self.assertTrue(response.json()["authenticated"])

    # Unknown email: refused.
    def test_connect_with_wrong_email(self):
        User.objects.create_user(username="alice@test.ch", email="alice@test.ch", password="Lausanne-Velo-42!")
        response = self.client.post(
            "/api/auth/password_login/",
            data={"email":"ali@test.ch", "password": "Lausanne-Velo-42!"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)
        response = self.client.get("/api/me/")
        self.assertFalse(response.json()["authenticated"])

    # Wrong password: refused.
    def test_connect_with_wrong_password(self):
        User.objects.create_user(username="alice@test.ch", email="alice@test.ch", password="Lausanne-Velo-42!")
        response = self.client.post(
            "/api/auth/password_login/",
            data={"email":"alice@test.ch", "password": "Lausanne-Velo-4"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)
        response = self.client.get("/api/me/")
        self.assertFalse(response.json()["authenticated"])


# Microsoft login when emails collide or are missing.
class ConnectMicrosoft(TestCase):
    def setUp(self):
        Company.objects.create(name="RAG42", tenant_id="22222222-2222-2222-2222-222222222222")

    # The email already belongs to an account: refused, no automatic link.
    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_connect_microsoft_with_email_login_in_db(self, fake_authorize):
        User.objects.create_user(
        username="anto",
        email="anto@example.com",
        )
        fake_authorize.return_value = faux_jeton
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/?login_error=email_taken")
        self.assertEqual(User.objects.count(), 1)

    # An account with an empty email does not block a Microsoft user.
    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_empty_email_user_does_not_block_microsoft_user(self, fake_authorize):
        User.objects.create_user(
            username="anto",
            email="",
        )
        fake_authorize.return_value = faux_jeton
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/")
        self.assertEqual(User.objects.count(), 2)
        self.assertEqual(User.objects.get(microsoft_oid=faux_jeton["userinfo"]["oid"]).email, "anto@example.com")

    # Two Microsoft users without email can both exist.
    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_two_microsoft_users_without_email(self, fake_authorize):
        fake_authorize.return_value = jeton_sans_email_1
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response["Location"], "/")
        self.client.logout()
        fake_authorize.return_value = jeton_sans_email_2
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response["Location"], "/")
        self.assertEqual(User.objects.count(), 2)
        self.assertIsNone(User.objects.get(microsoft_oid=jeton_sans_email_1["userinfo"]["oid"]).email)


# Link a Microsoft account to an existing account.
class LinkMicrosoftTests(TestCase):
    def setUp(self):
        Company.objects.create(name="RAG42", tenant_id="22222222-2222-2222-2222-222222222222")

    # Case B: someone ALREADY logged in (email + password) clicks "Link my Microsoft account".

    # The Microsoft account is linked to the logged-in user.
    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_link_microsoft_to_logged_in_user(self, fake_authorize):
        alice = User.objects.create_user(
            username="alice@test.ch",
            email="alice@test.ch",
            password="Lausanne-Velo-42!",
        )
        self.client.force_login(alice)
        fake_authorize.return_value = faux_jeton
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response["Location"], "/?link=ok")
        self.assertEqual(User.objects.count(), 1)
        alice.refresh_from_db()
        self.assertEqual(str(alice.microsoft_oid), faux_jeton["userinfo"]["oid"])
        self.assertEqual(str(alice.microsoft_tid), faux_jeton["userinfo"]["tid"])

    # A Microsoft account already used by someone else cannot be linked.
    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_link_refused_if_oid_belongs_to_other_user(self, fake_authorize):
        User.objects.create_user(
            username="bob",
            microsoft_oid=faux_jeton["userinfo"]["oid"],
        )
        alice = User.objects.create_user(
            username="alice@test.ch",
            email="alice@test.ch",
            password="Lausanne-Velo-42!",
        )
        self.client.force_login(alice)
        fake_authorize.return_value = faux_jeton
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response["Location"], "/?link_error=oid_taken")
        alice.refresh_from_db()
        self.assertIsNone(alice.microsoft_oid)
        self.assertEqual(User.objects.count(), 2)

    # Linking the same account twice changes nothing.
    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_link_same_account_twice(self, fake_authorize):
        alice = User.objects.create_user(
            username="alice@test.ch",
            email="alice@test.ch",
            password="Lausanne-Velo-42!",
            microsoft_oid=faux_jeton["userinfo"]["oid"],
        )
        self.client.force_login(alice)
        fake_authorize.return_value = faux_jeton
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response["Location"], "/?link=ok")
        self.assertEqual(User.objects.count(), 1)
        alice.refresh_from_db()
        self.assertEqual(str(alice.microsoft_oid), faux_jeton["userinfo"]["oid"])


# An admin changes someone's role, level or admin option.
class AdminUpdateUserTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="marc", email="marc@test.com", role=User.Role.EMPLOYEE, is_admin=True)
        self.julie = User.objects.create_user(username="julie", email="julie@test.com", role=User.Role.EMPLOYEE)
        self.url = f"/api/admin/users/{self.julie.id}/"

    # A visitor is refused (401).
    def test_anonymous_is_refused(self):
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 401)

    # A normal employee is refused (403). She targets Marc, not herself, to test the right rule.
    def test_non_admin_is_refused(self):
        self.client.force_login(self.julie)
        response = self.client.post(f"/api/admin/users/{self.admin.id}/")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], "admin only")

    # An admin is accepted.
    def test_admin_is_allow(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={}, content_type="application/json")
        self.assertEqual(response.status_code, 200)

    # The account to modify does not exist (404).
    def test_unknown_user(self):
        self.client.force_login(self.admin)
        response = self.client.post("/api/admin/users/99999/")
        self.assertEqual(response.status_code, 404)

    # An admin cannot modify their own account.
    def test_admin_cannot_modifiy_himself(self):
        self.client.force_login(self.admin)
        response = self.client.post(f"/api/admin/users/{self.admin.id}/")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], "cannot modify your own account")

    # The level changes, the role does not, and the log says who did what.
    def test_admin_changes_level(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"level": 3}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.level, User.Level.DIRECTION)
        self.assertEqual(self.julie.role, User.Role.EMPLOYEE)
        log = AdminLog.objects.get()
        self.assertEqual(log.admin, self.admin)
        self.assertEqual(log.target, self.julie)
        self.assertEqual((log.field, log.old_value, log.new_value), ("level", "1", "3"))

    # The role changes, the level does not, and the log says who did what.
    def test_admin_changes_role(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"role": "guest"}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.role, User.Role.GUEST)
        self.assertEqual(self.julie.level, User.Level.MEMBER)
        log = AdminLog.objects.get()
        self.assertEqual(log.admin, self.admin)
        self.assertEqual(log.target, self.julie)
        self.assertEqual((log.field, log.old_value, log.new_value), ("role", "employee", "guest"))

    # A role that does not exist is refused, nothing changes.
    def test_invalid_role(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"role": "chef"}, content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.role, User.Role.EMPLOYEE)
        self.assertEqual(AdminLog.objects.count(), 0)

    # Good role but bad level: nothing changes, not even the role.
    def test_invalid_level_changes_nothing(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"role": "guest", "level": 12}, content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.role, User.Role.EMPLOYEE)
        self.assertEqual(self.julie.level, User.Level.MEMBER)
        self.assertEqual(AdminLog.objects.count(), 0)

    # Sending the current values writes nothing in the log.
    def test_same_values_are_not_logged(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"role": "employee", "level": 1}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AdminLog.objects.count(), 0)

    # An admin can name a second admin, and it is logged.
    def test_admin_names_second_admin(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"is_admin": True}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["is_admin"], True)
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.is_admin, True)
        log = AdminLog.objects.get()
        self.assertEqual(log.admin, self.admin)
        self.assertEqual(log.target, self.julie)
        self.assertEqual((log.field, log.old_value, log.new_value), ("is_admin", "False", "True"))

    # An admin can remove the other admin, and it is logged.
    def test_admin_removes_other_admin(self):
        self.julie.is_admin = True
        self.julie.save()
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"is_admin": False}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.is_admin, False)
        log = AdminLog.objects.get()
        self.assertEqual((log.field, log.old_value, log.new_value), ("is_admin", "True", "False"))

    # is_admin must be true or false: otherwise nothing changes.
    def test_invalid_is_admin_changes_nothing(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"level": 3, "is_admin": "oui"}, content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.level, User.Level.MEMBER)
        self.assertEqual(self.julie.is_admin, False)
        self.assertEqual(AdminLog.objects.count(), 0)

    # Only an employee can be admin: a guest is refused.
    def test_guest_cannot_become_admin(self):
        self.julie.role = User.Role.GUEST
        self.julie.save()
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"is_admin": True}, content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "only employees can be admin")
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.is_admin, False)

    # An admin cannot become guest while still admin.
    def test_admin_cannot_become_guest(self):
        self.julie.is_admin = True
        self.julie.save()
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"role": "guest"}, content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "only employees can be admin")
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.role, User.Role.EMPLOYEE)
        self.assertEqual(AdminLog.objects.count(), 0)

    # Two admins maximum: the third is refused.
    def test_third_admin_is_refused(self):
        User.objects.create_user(username="paul", email="paul@test.com", role=User.Role.EMPLOYEE, is_admin=True)
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"is_admin": True}, content_type="application/json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"], "two admins maximum")
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.is_admin, False)
        self.assertEqual(AdminLog.objects.count(), 0)

    # With two admins, the second one can still be modified.
    def test_second_admin_can_still_be_modified(self):
        self.julie.is_admin = True
        self.julie.save()
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data={"level": 3}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.level, User.Level.DIRECTION)
        self.assertEqual(self.julie.is_admin, True)


# The admin page listing every account.
class AdminListUsersTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="marc", email="marc@test.com",
                                              first_name="Marc", last_name="Dupont",
                                              role=User.Role.EMPLOYEE, is_admin=True)
        self.julie = User.objects.create_user(username="julie", email="julie@test.com",
                                              first_name="Julie", last_name="Martin",
                                              password="Lausanne-Velo-42!",
                                              role=User.Role.GUEST, level=User.Level.MANAGER)
        self.rh = Department.objects.create(name="RH")
        self.finance = Department.objects.create(name="Finance")

    # A visitor is refused and gets no list.
    def test_anonymous_is_refused(self):
        response = self.client.get("/api/admin/users/")
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("users", response.json())

    # A non-admin is refused and gets no list.
    def test_non_admin_is_refused(self):
        self.client.force_login(self.julie)
        response = self.client.get("/api/admin/users/")
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("users", response.json())

    # The admin sees everybody, with exactly the expected fields.
    def test_admin_sees_every_user_with_exact_fields(self):
        self.admin.departments.set([self.rh, self.finance])
        self.julie.departments.set([self.rh])
        # exact comparison: a missing user, a missing field or a leaked field (password...) fails
        self.client.force_login(self.admin)
        response = self.client.get("/api/admin/users/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"users": [
            {"id": self.admin.id, "email": "marc@test.com", "name": "Marc Dupont",
             "role": "employee", "level": 1, "is_admin": True,
             "departments": [{"id": self.finance.id, "name": "Finance"}, {"id": self.rh.id, "name": "RH"}]},
            {"id": self.julie.id, "email": "julie@test.com", "name": "Julie Martin",
             "role": "guest", "level": 2, "is_admin": False,
             "departments": [{"id": self.rh.id, "name": "RH"}]},
        ]})

    # Someone without any department gets an empty list.
    def test_user_without_department(self):
        self.client.force_login(self.admin)
        response = self.client.get("/api/admin/users/")
        self.assertEqual([user["departments"] for user in response.json()["users"]], [[], []])

    # Modifying someone does not move them in the list.
    def test_order_does_not_change_after_update(self):
        self.admin.level = User.Level.DIRECTION
        self.admin.save()
        self.client.force_login(self.admin)
        response = self.client.get("/api/admin/users/")
        ids = [user["id"] for user in response.json()["users"]]
        self.assertEqual(ids, [self.admin.id, self.julie.id])

    # This page is read only.
    def test_post_is_not_allowed(self):
        self.client.force_login(self.admin)
        response = self.client.post("/api/admin/users/")
        self.assertEqual(response.status_code, 405)


# The admin lists and creates departments.
class AdminDepartmentsTests(TestCase):
    url = "/api/admin/departments/"

    def setUp(self):
        self.admin = User.objects.create_user(username="marc", email="marc@test.com",
                                              role=User.Role.EMPLOYEE, is_admin=True)
        self.julie = User.objects.create_user(username="julie", email="julie@test.com",
                                              role=User.Role.EMPLOYEE)

    def create(self, name):
        return self.client.post(self.url, data={"name": name}, content_type="application/json")

    # A visitor can neither list nor create.
    def test_anonymous_is_refused(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.create("RH").status_code, 401)
        self.assertEqual(Department.objects.count(), 0)

    # A non-admin can neither list nor create.
    def test_non_admin_is_refused(self):
        self.client.force_login(self.julie)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.create("RH").status_code, 403)
        self.assertEqual(Department.objects.count(), 0)

    # Departments are sorted by name.
    def test_list_is_sorted_by_name(self):
        sales = Department.objects.create(name="Sales")
        rh = Department.objects.create(name="RH")
        self.client.force_login(self.admin)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"departments": [
            {"id": rh.id, "name": "RH"},
            {"id": sales.id, "name": "Sales"},
        ]})

    # Spaces around the name are removed.
    def test_create_department_without_extra_spaces(self):
        self.client.force_login(self.admin)
        response = self.create("  RH ")
        self.assertEqual(response.status_code, 201)
        department = Department.objects.get()
        self.assertEqual(department.name, "RH")
        self.assertEqual(response.json(), {"id": department.id, "name": "RH"})

    # "RH", "rh" and " Rh " are the same department.
    def test_same_name_is_refused_even_in_lowercase(self):
        Department.objects.create(name="RH")
        self.client.force_login(self.admin)
        for name in ["RH", "rh", " Rh "]:
            with self.subTest(name=name):
                response = self.create(name)
                self.assertEqual(response.status_code, 409)
                self.assertEqual(response.json()["error"], "department already exists")
        self.assertEqual(Department.objects.count(), 1)

    # Empty, too long or non-text names are refused.
    def test_invalid_names_are_refused(self):
        self.client.force_login(self.admin)
        for name in ["", "   ", None, 42, "x" * 101]:
            with self.subTest(name=name):
                response = self.create(name)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"], "invalid name")
        self.assertEqual(Department.objects.count(), 0)

    # 100 characters is the limit, and it is accepted.
    def test_name_of_100_characters_is_accepted(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.create("x" * 100).status_code, 201)

    # A body that is not JSON is refused.
    def test_invalid_json(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.url, data="pas du json", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid JSON")


# An admin chooses the departments of a user.
class UpdateUserDepartmentsTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="marc", email="marc@test.com",
                                              role=User.Role.EMPLOYEE, is_admin=True)
        self.julie = User.objects.create_user(username="julie", email="julie@test.com",
                                              role=User.Role.EMPLOYEE)
        self.rh = Department.objects.create(name="RH")
        self.sales = Department.objects.create(name="Sales")
        self.finance = Department.objects.create(name="Finance")
        self.client.force_login(self.admin)

    def update(self, data):
        return self.client.post(f"/api/admin/users/{self.julie.id}/", data=data, content_type="application/json")

    def names(self):
        return sorted(department.name for department in self.julie.departments.all())

    # The user joins two departments, and it is logged.
    def test_add_departments(self):
        response = self.update({"departments": [self.sales.id, self.rh.id]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.names(), ["RH", "Sales"])
        log = AdminLog.objects.get()
        self.assertEqual(log.admin, self.admin)
        self.assertEqual(log.target, self.julie)
        self.assertEqual((log.field, log.old_value, log.new_value), ("departments", "", "RH, Sales"))

    # The new list replaces the old one, the log keeps before and after.
    def test_new_list_replaces_old_one(self):
        self.julie.departments.set([self.rh, self.sales])
        response = self.update({"departments": [self.rh.id, self.finance.id]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.names(), ["Finance", "RH"])
        log = AdminLog.objects.get()
        self.assertEqual((log.old_value, log.new_value), ("RH, Sales", "Finance, RH"))

    # An empty list removes the user from every department.
    def test_empty_list_removes_everything(self):
        self.julie.departments.set([self.rh])
        response = self.update({"departments": []})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.names(), [])
        log = AdminLog.objects.get()
        self.assertEqual((log.old_value, log.new_value), ("RH", ""))

    # Changing only the level does not touch the departments.
    def test_departments_are_kept_when_not_sent(self):
        self.julie.departments.set([self.rh])
        response = self.update({"level": 2})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.names(), ["RH"])
        self.assertEqual(AdminLog.objects.get().field, "level")

    # Unknown id or wrong format: nothing changes, not even the level.
    def test_invalid_departments_change_nothing(self):
        self.julie.departments.set([self.rh])
        for value in [[self.sales.id, 99999], ["Sales"], "Sales", self.sales.id, None]:
            with self.subTest(value=value):
                response = self.update({"level": 3, "departments": value})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"], "invalid departments")
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.level, User.Level.MEMBER)
        self.assertEqual(self.names(), ["RH"])
        self.assertEqual(AdminLog.objects.count(), 0)

    # Sending the same departments writes nothing in the log.
    def test_same_departments_are_not_logged(self):
        self.julie.departments.set([self.rh, self.sales])
        response = self.update({"departments": [self.sales.id, self.rh.id]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AdminLog.objects.count(), 0)

    # The same id twice counts once.
    def test_duplicate_id_is_accepted_once(self):
        response = self.update({"departments": [self.rh.id, self.rh.id]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.names(), ["RH"])

    # The two-admin limit must not block changes on normal employees.
    def test_employee_can_be_modified_when_there_are_two_admins(self):
        User.objects.create_user(username="paul", email="paul@test.com", role=User.Role.EMPLOYEE, is_admin=True)
        response = self.update({"level": 2})
        self.assertEqual(response.status_code, 200)
        self.julie.refresh_from_db()
        self.assertEqual(self.julie.level, User.Level.MANAGER)

    # A body that is not JSON is refused.
    def test_invalid_json(self):
        response = self.client.post(f"/api/admin/users/{self.julie.id}/", data="pas du json", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid JSON")


# Only our company may log in with Microsoft.
class TenantTests(TestCase):
    def callback_with(self, fake_authorize, userinfo):
        fake_authorize.return_value = {"userinfo": userinfo}
        response = self.client.get("/api/auth/callback/")
        self.assertEqual(response["Location"], "/?login_error=wrong_tenant")
        self.assertEqual(User.objects.count(), 0)

    # No company in the database: nobody gets in.
    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_refused_when_no_company_is_configured(self, fake_authorize):
        self.callback_with(fake_authorize, faux_jeton["userinfo"])

    # Microsoft did not say which company the user is from: refused.
    @patch("accounts.views.oauth.oidc.authorize_access_token")
    def test_refused_when_token_has_no_tid(self, fake_authorize):
        Company.objects.create(name="RAG42", tenant_id="22222222-2222-2222-2222-222222222222")
        self.callback_with(fake_authorize, {"oid": faux_jeton["userinfo"]["oid"], "email": "anto@example.com"})


# Each route only accepts its own method, plus invalid JSON on login.
class HttpMethodTests(TestCase):
    # GET instead of POST, or the opposite: refused (405).
    def test_wrong_method_is_refused(self):
        admin = User.objects.create_user(username="marc", email="marc@test.com",
                                         role=User.Role.EMPLOYEE, is_admin=True)
        self.client.force_login(admin)
        for method, url in [
            ("POST", "/api/me/"),
            ("POST", "/api/auth/login/"),
            ("POST", "/api/auth/callback/"),
            ("GET", "/api/auth/register/"),
            ("GET", "/api/auth/password_login/"),
            ("GET", f"/api/admin/users/{admin.id}/"),
            ("DELETE", "/api/admin/departments/"),
        ]:
            with self.subTest(method=method, url=url):
                self.assertEqual(self.client.generic(method, url).status_code, 405)

    # A body that is not JSON is refused.
    def test_password_login_with_invalid_json(self):
        response = self.client.post("/api/auth/password_login/", data="pas du json", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid JSON")


# The create_admin command, run on the server.
class CreateAdminCommandTests(TestCase):
    password = "Lausanne-Velo-42!"

    def run_command(self, answers, passwords=()):
        # fake keyboard: "answers" are given to input(), "passwords" to getpass()
        output = StringIO()
        with patch("builtins.input", side_effect=answers), \
             patch("accounts.management.commands.create_admin.getpass", side_effect=passwords):
            call_command("create_admin", stdout=output)
        return output.getvalue()

    # Unknown email: a new employee + admin account is created.
    def test_create_new_admin(self):
        output = self.run_command(["marc@test.com"], [self.password, self.password])
        user = User.objects.get()
        self.assertEqual((user.email, user.role, user.is_admin), ("marc@test.com", User.Role.EMPLOYEE, True))
        self.assertTrue(user.check_password(self.password))
        self.assertIn("Admin created", output)

    # Known email + yes: the account becomes admin and keeps its password.
    def test_existing_account_becomes_admin_and_keeps_password(self):
        User.objects.create_user(username="marc@test.com", email="marc@test.com", password=self.password)
        output = self.run_command(["marc@test.com", "yes"])
        user = User.objects.get()
        self.assertEqual((user.role, user.is_admin), (User.Role.EMPLOYEE, True))
        self.assertTrue(user.check_password(self.password))
        self.assertIn("Existing account is now admin", output)

    # Known email + no: nothing changes.
    def test_existing_account_is_unchanged_without_confirmation(self):
        User.objects.create_user(username="marc@test.com", email="marc@test.com", password=self.password)
        with self.assertRaisesMessage(CommandError, "Cancelled"):
            self.run_command(["marc@test.com", "no"])
        user = User.objects.get()
        self.assertEqual((user.role, user.is_admin), (User.Role.PENDING, False))

    # Bad email, different passwords or weak password: nothing is created.
    def test_invalid_input_creates_nothing(self):
        for email, passwords, message in [
            ("", [], "Admin email is required"),
            ("abc", [], "error invalid email"),
            ("marc@test.com", [self.password, "autre"], "error Different password"),
            ("marc@test.com", ["12345678", "12345678"], "This password is entirely numeric."),
            ("marc@test.com", ["marc@test.com", "marc@test.com"], "The password is too similar to the email."),
        ]:
            with self.subTest(email=email, message=message):
                with self.assertRaisesMessage(CommandError, message):
                    self.run_command([email], passwords)
        self.assertEqual(User.objects.count(), 0)
