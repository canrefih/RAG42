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
    departments = models.ManyToManyField("Department", blank=True, related_name="members")

class Company(models.Model):
    name = models.CharField(max_length=200)
    tenant_id = models.UUIDField(unique=True)
    def __str__(self):
        return self.name

class AdminLog(models.Model):
    admin = models.ForeignKey(User, on_delete=models.PROTECT, related_name="admin_actions")
    target = models.ForeignKey(User, on_delete=models.PROTECT, related_name="admin_changes")
    field = models.CharField(max_length=50)
    old_value = models.CharField(max_length=50)
    new_value = models.CharField(max_length=50)
    created_at = models.DateTimeField(auto_now_add=True)

class Department(models.Model):
    name = models.CharField(max_length=100, unique=True)
    def __str__(self):
        return self.name
