from django.http import JsonResponse
from django.urls import path, include
from django.views.decorators.http import require_safe


@require_safe
def hello_world(request):
    return JsonResponse({"message": "Hello world!", "service": "backend"})


@require_safe
def test_ping(request):
	return JsonResponse({"status": "ok"})


urlpatterns = [
    path("api/", hello_world, name="hello-world"),
    path("api/ping/", test_ping, name="ping"),
    path("api/", include("accounts.urls")),
]

