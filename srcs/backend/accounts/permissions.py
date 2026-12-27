from .models import User



def can_read(document, employee, departments, role, level):
    if role not in (User.Role.GUEST, User.Role.EMPLOYEE):
        return False
    if role == User.Role.EMPLOYEE and level == User.Level.DIRECTION:
        return True
    if employee in document["allowed"]:
        return True
    for department in departments:
        if department in document["allowed"] and level >= document["min_level"]:
            return True
    if role != User.Role.EMPLOYEE:
        return False
    if document["access_scope"] == "all":
        return True
    if document["owner"] == employee:
        return True
    return False


def readable_documents(documents, employee, departments, role, level):
    result = []
    for document in documents:
        if can_read(document, employee, departments, role, level):
            result.append(document)
    return result

