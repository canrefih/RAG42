from django.http import JsonResponse
from django.views.decorators.http import require_safe, require_POST
from django.urls import reverse
from .oauth import oauth
from .models import User
from django.contrib.auth import login, logout
from django.shortcuts import redirect
from authlib.integrations.base_client import OAuthError
from django.views.decorators.csrf import ensure_csrf_cookie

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
    user = User.objects.filter(microsoft_oid=oid).first()
    if user is None:
        user = User.objects.create_user(
            username=oid,
            email=claims.get("email", ""),
            microsoft_oid=oid,
            microsoft_tid=claims.get("tid"),
        )
    user.first_name = claims.get("given_name", "")
    user.last_name = claims.get("family_name", "")
    user.save()
    login(request, user)
    return redirect("/")

@require_POST #only post
def oidc_logout(request):
    logout(request)
    return JsonResponse({"authenticated": False})


