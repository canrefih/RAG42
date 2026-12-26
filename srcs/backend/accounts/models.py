from django.db import models
from django.contrib.auth.models import AbstractUser

# Create your models here.



class User(AbstractUser):
    class Role(models.TextChoices):
        PENDING = "pending"
        GUEST = "guest"
        EMPLOYEE = "employee"

    class Level(models.IntegerChoices):
        MEMBER = 1
        MANAGER = 2
        DIRECTION = 3

    email = models.EmailField(unique=True, null=True, blank=True)
    microsoft_oid = models.UUIDField(unique=True, null=True, blank=True)
    microsoft_tid = models.UUIDField(unique=False, null=True, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PENDING)
    level = models.PositiveSmallIntegerField(choices=Level.choices, default=Level.MEMBER)
    is_admin = models.BooleanField(default=False)

class Company(models.Model):
    name = models.CharField(max_length=200)
    tenant_id = models.UUIDField(unique=True)
    def __str__(self):
        return self.name


