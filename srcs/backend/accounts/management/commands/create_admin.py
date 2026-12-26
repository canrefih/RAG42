from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from getpass import getpass
from django.contrib.auth.password_validation import validate_password
from accounts.models import User



class Command(BaseCommand):
    help = "Crée le premier admin"

    def handle(self, *args, **options):
        email = input("Admin email : ")
        if email == "":
            raise CommandError("Admin email is required")
        try:
            validate_email(email)
        except ValidationError:
            raise CommandError("error invalid email")
        user = User.objects.filter(email=email).first()
        if user is not None:
            answer = input ("This account already exists. Make it admin (yes/no) : ")
            if answer != "yes":
                raise CommandError("Cancelled")
            user.role = User.Role.EMPLOYEE
            user.is_admin = True
            user.save()
            self.stdout.write("Existing account is now admin")
            return
        pass1 = getpass("Password: ")
        pass2 = getpass("Check password: ")
        if pass1 != pass2:
            raise CommandError("error Different password")
        try:
            validate_password(pass1, user=User(email=email))
        except ValidationError as error:
            raise CommandError(" ". join(error.messages))
        User.objects.create_user(username=email, email=email, password=pass1, role=User.Role.EMPLOYEE, is_admin=True)
        self.stdout.write("Admin created")
