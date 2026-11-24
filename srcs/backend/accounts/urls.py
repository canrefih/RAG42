from django.urls import path
from .views import me, oidc_callback, oidc_login, oidc_logout



urlpatterns = [
    path("me/", me, name="me"),
    path("auth/login/", oidc_login, name="oidc-login"),
    path("auth/callback/", oidc_callback, name="oidc-callback"),
    path("auth/logout/", oidc_logout, name="oidc-logout"),
]
