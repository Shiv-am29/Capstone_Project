from django.urls import path

from . import views

# The namespace lets templates and tests reverse these routes as "devices:dashboard"
# and "devices:device_list" instead of hardcoding "/" and "/devices/".
app_name = "devices"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("devices/", views.device_list, name="device_list"),
]
