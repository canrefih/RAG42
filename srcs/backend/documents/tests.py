from django.test import TestCase
from accounts.models import User, Department
from .models import Document
from .permissions import can_read, readable_documents


# Who can read which document, checked on real rows of the database.
class DocumentAccessTests(TestCase):
    def setUp(self):
        self.rh = Department.objects.create(name="RH")
        self.sales = Department.objects.create(name="Sales")
        self.bob = self.create_user("bob")

    def create_user(self, name, role=User.Role.EMPLOYEE, level=User.Level.MEMBER, departments=()):
        user = User.objects.create_user(username=name, email=f"{name}@test.com", role=role, level=level)
        user.departments.set(departments)
        return user

    def create_document(self, title="doc", departments=(), shared_with=(), **fields):
        # by default: restricted, level 1, owned by Bob and shared with nobody
        document = Document.objects.create(title=title, file="documents/test.txt", owner=self.bob, **fields)
        document.departments.set(departments)
        document.shared_with.set(shared_with)
        return document

    # The owner reads their own document.
    def test_owner_can_read(self):
        self.assertIs(can_read(self.create_document(), self.bob), True)

    # A private document is refused to a colleague, even an admin.
    def test_private_document_is_refused(self):
        document = self.create_document()
        alice = self.create_user("alice", level=User.Level.MANAGER, departments=[self.rh])
        self.assertIs(can_read(document, alice), False)
        alice.is_admin = True
        alice.save()
        self.assertIs(can_read(document, alice), False)

    # Open to the whole company: every employee reads, a guest does not.
    def test_document_for_all(self):
        document = self.create_document(access_scope=Document.AccessScope.ALL)
        self.assertIs(can_read(document, self.create_user("alice")), True)
        self.assertIs(can_read(document, self.create_user("guest", role=User.Role.GUEST)), False)

    # Shared personally: employee and guest can read, whatever the level of the document.
    def test_shared_personally(self):
        alice = self.create_user("alice")
        guest = self.create_user("guest", role=User.Role.GUEST)
        document = self.create_document(shared_with=[alice, guest], min_level=User.Level.DIRECTION)
        self.assertIs(can_read(document, alice), True)
        self.assertIs(can_read(document, guest), True)
        self.assertIs(can_read(document, self.create_user("other")), False)

    # Department document: right department AND high enough level, for employees and guests.
    def test_department_and_level(self):
        document = self.create_document(departments=[self.rh], min_level=User.Level.MANAGER)
        cases = [
            (User.Level.MEMBER, [self.rh], False),    # HR trainee: level too low
            (User.Level.MANAGER, [self.rh], True),    # HR manager
            (User.Level.MANAGER, [self.sales], False),  # sales manager: wrong department
            (User.Level.MANAGER, [self.sales, self.rh], True),  # one matching department is enough
            (User.Level.MANAGER, [], False),
        ]
        for role in [User.Role.EMPLOYEE, User.Role.GUEST]:
            for number, (level, departments, expected) in enumerate(cases):
                with self.subTest(role=role, case=number):
                    user = self.create_user(f"{role}{number}", role=role, level=level, departments=departments)
                    self.assertIs(can_read(document, user), expected)

    # Direction reads everything, even a private document. A guest set to level 3 by mistake does not.
    def test_direction_reads_everything(self):
        document = self.create_document()
        boss = self.create_user("boss", level=User.Level.DIRECTION)
        guest = self.create_user("guest", role=User.Role.GUEST, level=User.Level.DIRECTION)
        self.assertIs(can_read(document, boss), True)
        self.assertIs(can_read(document, guest), False)

    # A pending account reads nothing, even with every other right.
    def test_pending_reads_nothing(self):
        pending = self.create_user("pending", role=User.Role.PENDING, level=User.Level.DIRECTION, departments=[self.rh])
        document = self.create_document(access_scope=Document.AccessScope.ALL, departments=[self.rh], shared_with=[pending])
        document.owner = pending
        document.save()
        self.assertIs(can_read(document, pending), False)

    # Someone who became a guest no longer reads their old documents.
    def test_guest_owner_is_refused(self):
        document = self.create_document()
        self.bob.role = User.Role.GUEST
        self.bob.save()
        self.assertIs(can_read(document, self.bob), False)

    # The list keeps only the readable documents, most recent first.
    def test_readable_documents(self):
        first = self.create_document("rh", departments=[self.rh])
        self.create_document("sales", departments=[self.sales])
        self.create_document("private")
        last = self.create_document("all", access_scope=Document.AccessScope.ALL)
        alice = self.create_user("alice", departments=[self.rh])
        self.assertEqual(readable_documents(alice), [last, first])
        self.assertEqual(readable_documents(self.create_user("guest", role=User.Role.GUEST)), [])
