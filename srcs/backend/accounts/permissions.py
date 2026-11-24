def can_read(document, employee, departments):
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


def readable_documents(documents, employee, departments):
    result = []
    for document in documents:
        if can_read(document, employee, departments):
            result.append(document)
    return result
