from django.urls import path
from .views import me, oidc_callback, oidc_login, oidc_logout, register, password_login, admin_update_user, admin_list_users, admin_departments



urlpatterns = [
    path("me/", me, name="me"),
    path("auth/login/", oidc_login, name="oidc-login"),
    path("auth/callback/", oidc_callback, name="oidc-callback"),
    path("auth/logout/", oidc_logout, name="oidc-logout"),
    path("auth/register/", register, name="register"),
    path("auth/password_login/", password_login, name="password-login"),
    path("admin/users/<int:user_id>/", admin_update_user, name="admin_update_user"),
    path("admin/users/", admin_list_users, name="admin-list-users"),
    path("admin/departments/", admin_departments, name="admin-departments"),
]
