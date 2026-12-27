from django.http import JsonResponse
from django.views.decorators.http import require_safe, require_POST, require_http_methods
from django.urls import reverse
from .oauth import oauth
from .models import User, Company, AdminLog, Department
from django.contrib.auth import login, logout, authenticate
from django.shortcuts import redirect
from authlib.integrations.base_client import OAuthError
from django.views.decorators.csrf import ensure_csrf_cookie
import json
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password




# Create your views here.

@ensure_csrf_cookie #add cookies for Cross-site request forgery
@require_safe #only get
def me(request):
    if request.user.is_authenticated:
        return JsonResponse({"authenticated": True,
                             "username": request.user.username,
                             "name": request.user.get_full_name(),
                             })
    else:
        return JsonResponse({"authenticated": False})


@require_safe
def oidc_login(request):
    redirect_uri = request.build_absolute_uri(reverse("oidc-callback"))
    return oauth.oidc.authorize_redirect(request, redirect_uri)


@require_safe
def oidc_callback(request):
    try: #try catch python for cancelled login
        token = oauth.oidc.authorize_access_token(request)
    except OAuthError:
        return redirect("/?login_error=1")

    claims = token["userinfo"]
    oid = claims["oid"]
    tid = claims.get("tid") # .get: missing claim -> None -> refused below, no crash
    company = Company.objects.first()
    expected_tid = None

    if company is not None:
        expected_tid = str(company.tenant_id)
    if tid is None or expected_tid is None or tid.lower() != expected_tid.lower():
        return redirect("/?login_error=wrong_tenant") # fail closed: no company configured = nobody gets in

    user = User.objects.filter(microsoft_oid=oid).first()
    if request.user.is_authenticated:
        if user is not None and user != request.user:
            return redirect("/?link_error=oid_taken")
        request.user.microsoft_oid = oid
        request.user.microsoft_tid = tid
        request.user.save()
        return redirect("/?link=ok")

    email = claims.get("email")
    if user is None:
        if email and User.objects.filter(email=email).exists(): #skip case if no microsoft mail is given and get double ""
            return redirect("/?login_error=email_taken")
        else:
            user = User(
            username=oid,
            email=email,
            microsoft_oid=oid,
            microsoft_tid=tid,
            )
            user.set_unusable_password()

    user.first_name = claims.get("given_name", "")
    user.last_name = claims.get("family_name", "")
    user.save()
    login(request, user)
    return redirect("/")

@require_POST #only post
def oidc_logout(request):
    logout(request)
    return JsonResponse({"authenticated": False})


@require_POST
def register(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "invalid JSON"}, status=400)
    email = data.get("email")
    password = data.get("password")
    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse({"error": "invalid email"}, status=400)
    if User.objects.filter(email=email).exists():
        return JsonResponse({"error": "email already used"}, status=409)
    if not password:
        return JsonResponse({"error": "password required"}, status=400)
    try:
        validate_password(password, user=User(email=email))
    except ValidationError as error:
        return JsonResponse({"error": "weak password", "details": error.messages}, status=400)
    user = User.objects.create_user(username=email, email=email, password=password)
    return JsonResponse({"email": user.email}, status=201)


@require_POST
def password_login(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "invalid JSON"}, status=400)
    email = data.get("email")
    password = data.get("password")
    user = authenticate(request, username=email, password=password)
    if user is None:
        return JsonResponse({"error": "Invalid mail or password"}, status=401)
    login(request, user)
    return JsonResponse({"authenticated": True},status=200)


def admin_error(request):
    if not request.user.is_authenticated:
        return JsonResponse({"authenticated" : False,
                             "error" : "not authenticated"},
                             status=401)
    if not request.user.is_admin:
        return JsonResponse({"authenticated" : True,
                             "error" : "admin only"},
                             status=403)
    return None


@require_POST
def admin_update_user(request, user_id):
    error = admin_error(request)
    if error is not None:
        return error
    target = User.objects.filter(id=user_id).first()
    if target is None:
        return JsonResponse({"error" : "user not found"},status=404)
    if target == request.user:
        return JsonResponse({"error" : "cannot modify your own account"},status=403)
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error" : "invalid JSON"}, status=400)

    role = data.get("role", target.role)
    level  = data.get("level", target.level)
    is_admin = data.get("is_admin", target.is_admin)
    departments = None

    if role not in User.Role.values:
        return JsonResponse({"error" : "invalid role"}, status=400)
    if level not in User.Level.values:
        return JsonResponse({"error" : "invalid level"}, status=400)
    if not isinstance(is_admin, bool):
        return JsonResponse({"error": "invalid is_admin"}, status=400)
    if is_admin and role != User.Role.EMPLOYEE:
        return JsonResponse({"error": "only employees can be admin"}, status=400)
    if is_admin and not target.is_admin and User.objects.filter(is_admin=True).count() >= 2:
        return JsonResponse({"error": "two admins maximum"}, status=409)
    if "departments" in data:
        ids = data["departments"]
        if not isinstance(ids, list) or not all (isinstance(i, int) for i in ids):
            return JsonResponse({"error": "invalid departments"}, status=400)
        departments = set(Department.objects.filter(id__in=ids))
        if len(departments) != len(set(ids)):
            return JsonResponse({"error": "invalid departments"}, status=400)

    if role != target.role:
        AdminLog.objects.create(admin=request.user, target=target, field="role", old_value=target.role, new_value=role)
        target.role = role
    if level != target.level:
        AdminLog.objects.create(admin=request.user, target=target, field="level", old_value=str(target.level), new_value=str(level))
        target.level = level
    if is_admin != target.is_admin:
        AdminLog.objects.create(admin=request.user, target=target, field="is_admin", old_value=str(target.is_admin), new_value=str(is_admin))
        target.is_admin = is_admin
    if departments is not None:
        old_names = sorted(d.name for d in target.departments.all())
        new_names = sorted(d.name for d in departments)
        if old_names != new_names:
            AdminLog.objects.create(admin=request.user, target=target, field="departments", old_value=", ".join(old_names), new_value=", ".join(new_names))
            target.departments.set(departments)


    target.save()
    return JsonResponse({"user_id" : target.id, "role": target.role, "level": target.level, "is_admin": target.is_admin})

@require_safe
def admin_list_users(request):
    error = admin_error(request)
    if error is not None:
        return error
    users = []
    for user in User.objects.order_by("id"):
        departments = []
        for d in user.departments.order_by("name"):
            departments.append({"id": d.id, "name": d.name})
        users.append({"id": user.id,
                      "email": user.email,
                      "name": user.get_full_name(),
                      "role": user.role,
                      "level": user.level,
                      "is_admin": user.is_admin,
                      "departments": departments})
    return JsonResponse({"users": users})

@require_http_methods(["GET", "POST"])
def admin_departments(request):
    error = admin_error(request)
    if error is not None:
        return error
    if request.method == "GET":
        departments = []
        for department in Department.objects.order_by("name"):
           departments.append({"id": department.id, "name": department.name})
        return JsonResponse({"departments": departments})
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "invalid JSON"}, status=400)
    name = data.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        return JsonResponse({"error": "invalid name"}, status=400)
    name = name.strip() #strip remove space before and after words
    if Department.objects.filter(name__iexact=name).exists(): #iexact ignore uppercase
        return JsonResponse({"error": "department already exists"}, status=409)
    department = Department.objects.create(name=name)
    return JsonResponse({"id":department.id, "name": department.name}, status=201)



