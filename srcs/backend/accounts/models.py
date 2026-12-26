from django.db import models
from django.contrib.auth.models import AbstractUser

# Create your models here.



class User(AbstractUser):
    email = models.EmailField(unique=True, null=True, blank=True)
    microsoft_oid = models.UUIDField(unique=True, null=True, blank=True)
    microsoft_tid = models.UUIDField(unique=False, null=True, blank=True)
