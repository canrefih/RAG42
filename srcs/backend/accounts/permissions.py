from .models import User


def can_read(document, employee, departments, role):
    if role == User.Role.GUEST:
        return employee in document["allowed"]
    if role != User.Role.EMPLOYEE:
        return False
    if document["access_scope"] == "all":
        return True
    if document["owner"] == employee:
        return True
    if employee in document["allowed"]:
        return True
    for department in departments:
        if department in document["allowed"]:
            return True
    return False


def readable_documents(documents, employee, departments, role):
    result = []
    for document in documents:
        if can_read(document, employee, departments, role):
            result.append(document)
    return result

