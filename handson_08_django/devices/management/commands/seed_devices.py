"""Seed the NetPulse demo devices.

Run:  python manage.py seed_devices

Adds exactly 15 demo devices (5 routers, 5 switches and 5 servers; 11 online and 4
offline) spread over five locations. It is safe to run again: every device is looked
up by its device_id with get_or_create(), so a device that already exists is left
exactly as it is. The command never updates, resets or deletes a record.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from devices.models import Device
from devices.views import get_dashboard_counts

ROUTER, SWITCH, SERVER = (
    Device.DeviceType.ROUTER,
    Device.DeviceType.SWITCH,
    Device.DeviceType.SERVER,
)
ONLINE, OFFLINE = Device.Status.ONLINE, Device.Status.OFFLINE

# Every location has one router, one switch and one server. The IDs start with NP-DEMO
# so demo rows are easy to tell from your own, and all addresses are private (10.80.x.x).
# device_id, device_name, device_type, ip_address, status, location
DEMO_DEVICES = (
    ("NP-DEMO-RTR-001", "Chennai-Core-Router", ROUTER, "10.80.1.1", ONLINE, "Chennai"),
    ("NP-DEMO-RTR-002", "Bengaluru-Edge-Router", ROUTER, "10.80.1.2", ONLINE, "Bengaluru"),
    ("NP-DEMO-RTR-003", "Hyderabad-Branch-Router", ROUTER, "10.80.1.3", ONLINE, "Hyderabad"),
    ("NP-DEMO-RTR-004", "Coimbatore-Branch-Router", ROUTER, "10.80.1.4", OFFLINE, "Coimbatore"),
    ("NP-DEMO-RTR-005", "Mumbai-WAN-Router", ROUTER, "10.80.1.5", ONLINE, "Mumbai"),
    ("NP-DEMO-SW-001", "Chennai-Core-Switch", SWITCH, "10.80.2.1", ONLINE, "Chennai"),
    ("NP-DEMO-SW-002", "Bengaluru-Access-Switch", SWITCH, "10.80.2.2", ONLINE, "Bengaluru"),
    ("NP-DEMO-SW-003", "Hyderabad-Access-Switch", SWITCH, "10.80.2.3", OFFLINE, "Hyderabad"),
    ("NP-DEMO-SW-004", "Coimbatore-Floor-Switch", SWITCH, "10.80.2.4", ONLINE, "Coimbatore"),
    ("NP-DEMO-SW-005", "Mumbai-Distribution-Switch", SWITCH, "10.80.2.5", ONLINE, "Mumbai"),
    ("NP-DEMO-SRV-001", "Chennai-App-Server", SERVER, "10.80.3.1", ONLINE, "Chennai"),
    ("NP-DEMO-SRV-002", "Hyderabad-Web-Server", SERVER, "10.80.3.2", ONLINE, "Hyderabad"),
    ("NP-DEMO-SRV-003", "Mumbai-Database-Server", SERVER, "10.80.3.3", OFFLINE, "Mumbai"),
    ("NP-DEMO-SRV-004", "Bengaluru-File-Server", SERVER, "10.80.3.4", ONLINE, "Bengaluru"),
    ("NP-DEMO-SRV-005", "Coimbatore-Backup-Server", SERVER, "10.80.3.5", OFFLINE, "Coimbatore"),
)


class Command(BaseCommand):
    help = (
        "Add the 15 NetPulse demo devices. Safe to run again: devices that already "
        "exist are left untouched."
    )

    def handle(self, *args, **options):
        created = existing = 0
        self.stdout.write(f"Seeding {len(DEMO_DEVICES)} NetPulse demo devices...")

        # One transaction: either every missing demo device is added or none is.
        with transaction.atomic():
            for device_id, device_name, device_type, ip_address, status, location in DEMO_DEVICES:
                device, was_created = Device.objects.get_or_create(
                    device_id=device_id,
                    defaults={
                        "device_name": device_name,
                        "device_type": device_type,
                        "ip_address": ip_address,
                        "status": status,
                        "location": location,
                    },
                )
                if was_created:
                    created += 1
                    self.stdout.write(f"  created   {device.device_id:<16}  {device.device_name}")
                else:
                    existing += 1
                    self.stdout.write(
                        f"  existing  {device.device_id:<16}  {device.device_name} (left unchanged)"
                    )

        counts = get_dashboard_counts()
        self.stdout.write("")
        self.stdout.write(f"Created: {created}")
        self.stdout.write(f"Already existed: {existing}")
        self.stdout.write(
            self.style.SUCCESS(
                f"Total devices now: {counts['total']} ({counts['online']} online, "
                f"{counts['offline']} offline, {counts['locations']} locations)"
            )
        )
