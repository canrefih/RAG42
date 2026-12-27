from django.db import models
from accounts.models import User, Department

# Create your models here.

class Document(models.Model):
    class AccessScope(models.TextChoices):
        ALL = "all"
        RESTRICTED = "restricted"
    title = models.CharField(max_length=255)
    file = models.FileField(upload_to="documents/")
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name="documents") #Protext to no deleted if owner left compagny to keep documents
    access_scope = models.CharField(max_length=20, choices=AccessScope.choices, default=AccessScope.RESTRICTED)
    min_level = models.PositiveSmallIntegerField(choices=User.Level.choices, default=User.Level.MEMBER)
    departments = models.ManyToManyField(Department, blank=True, related_name="documents")
    shared_with = models.ManyToManyField(User, blank=True, related_name="shared_documents")
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return self.title
