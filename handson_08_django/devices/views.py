"""Views for the NetPulse dashboard and the device inventory.

How a request travels through Django (the Model-Template-View pattern):

    browser -> URL -> view -> model / ORM -> SQLite -> template -> browser

1. The browser asks for a page, for example GET /devices/?status=Offline.
2. Django matches the path against the URL patterns (netpulse_django/urls.py, then
   devices/urls.py) and calls the matching view function.
3. The view reads the query string and builds ORM queries on the Device model.
4. The ORM turns each query into SQL; SQLite runs it and returns the rows.
5. The view passes the rows to a template, which turns them into HTML.
6. Django sends that HTML back to the browser.

Both pages only read the database: they accept GET (and HEAD) and never write.
"""

from django.db.models import Q
from django.shortcuts import render
from django.views.decorators.http import require_safe

from .forms import DeviceFilterForm
from .models import Device

FILTER_FIELDS = ("q", "device_type", "status")


def get_dashboard_counts():
    """The four summary numbers; each one is a query against the database."""
    return {
        "total": Device.objects.count(),
        "online": Device.objects.filter(status=Device.Status.ONLINE).count(),
        "offline": Device.objects.filter(status=Device.Status.OFFLINE).count(),
        "locations": Device.objects.values("location").distinct().count(),
    }


def filter_devices(devices, q="", device_type="", status=""):
    """Narrow a queryset of devices; every argument is optional."""
    # Each word must appear in the name, ID, IP address or location, like the admin search.
    for word in q.split():
        devices = devices.filter(
            Q(device_name__icontains=word)
            | Q(device_id__icontains=word)
            | Q(ip_address__icontains=word)
            | Q(location__icontains=word)
        )
    if device_type:
        devices = devices.filter(device_type=device_type)
    if status:
        devices = devices.filter(status=status)
    return devices


def inventory_context(request, total_devices):
    """What the inventory table needs: the filtered rows, the form and the totals."""
    form = DeviceFilterForm(request.GET)
    form.is_valid()  # fills cleaned_data with the valid values and leaves out the invalid ones
    filters = {name: form.cleaned_data.get(name, "") for name in FILTER_FIELDS}
    newest_first = Device.objects.order_by("-created_at", "-id")
    return {
        "devices": list(filter_devices(newest_first, **filters)),
        "filter_form": form,
        "filters_active": any(filters.values()),
        "total_devices": total_devices,
    }


@require_safe
def dashboard(request):
    """GET / : the summary cards and the inventory."""
    counts = get_dashboard_counts()
    context = inventory_context(request, counts["total"])
    context["counts"] = counts
    return render(request, "devices/dashboard.html", context)


@require_safe
def device_list(request):
    """GET /devices/ : the inventory on its own."""
    context = inventory_context(request, Device.objects.count())
    return render(request, "devices/device_list.html", context)
