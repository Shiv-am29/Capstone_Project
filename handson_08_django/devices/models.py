from django.db import models


class Device(models.Model):
    """A network device that NetPulse keeps track of (one row in devices_device)."""

    class DeviceType(models.TextChoices):
        ROUTER = "Router", "Router"
        SWITCH = "Switch", "Switch"
        SERVER = "Server", "Server"

    class Status(models.TextChoices):
        ONLINE = "Online", "Online"
        OFFLINE = "Offline", "Offline"

    device_id = models.CharField(
        "device ID",
        max_length=20,
        unique=True,
        help_text="A unique ID of up to 20 characters, for example NP-DEMO-RTR-001.",
    )
    device_name = models.CharField("device name", max_length=100)
    device_type = models.CharField(
        "device type", max_length=10, choices=DeviceType.choices
    )
    ip_address = models.GenericIPAddressField("IP address")
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.ONLINE
    )
    location = models.CharField(max_length=100)
    created_at = models.DateTimeField("created at", auto_now_add=True)

    def __str__(self):
        return f"{self.device_name} ({self.device_id})"
