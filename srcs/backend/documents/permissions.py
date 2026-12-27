from accounts.models import User
from .models import Document

def can_read(document, user):
    if user.role not in (User.Role.GUEST, User.Role.EMPLOYEE):
        return False
    if user.role == User.Role.EMPLOYEE and user.level == User.Level.DIRECTION:
        return True
    if document.shared_with.filter(id=user.id).exists():
        return True
    same_department = document.departments.filter(members=user).exists()
    if same_department and user.level >= document.min_level:
        return True
    if user.role != User.Role.EMPLOYEE:
        return False
    if document.access_scope == Document.AccessScope.ALL:
        return True
    if document.owner == user:
        return True
    return False




def readable_documents(user):
    result = []
    for document in Document.objects.order_by("-created_at"):
        if can_read(document, user):
            result.append(document)
    return result

