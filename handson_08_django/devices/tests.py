import ipaddress
import re
from collections import Counter
from io import StringIO
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from .admin import DeviceAdmin
from .management.commands.seed_devices import DEMO_DEVICES
from .models import Device


def make_device(**overrides):
    """Save a valid Device; a test passes only the fields it cares about."""
    values = {
        "device_id": "RTR-001",
        "device_name": "Chennai-Core-Router",
        "device_type": Device.DeviceType.ROUTER,
        "ip_address": "10.0.0.1",
        "location": "Chennai",
    }
    values.update(overrides)
    return Device.objects.create(**values)


class DeviceModelTests(TestCase):
    def test_status_defaults_to_online(self):
        self.assertEqual(make_device().status, Device.Status.ONLINE)

    def test_created_at_is_filled_in_automatically(self):
        before = timezone.now()
        device = make_device()
        self.assertTrue(before <= device.created_at <= timezone.now())

    def test_device_id_must_be_unique(self):
        make_device()
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_device(device_name="Another router", ip_address="10.0.0.2")
        self.assertEqual(Device.objects.count(), 1)

    def test_full_clean_reports_a_duplicate_device_id(self):
        make_device()
        duplicate = Device(
            device_id="RTR-001",
            device_name="Another router",
            device_type=Device.DeviceType.ROUTER,
            ip_address="10.0.0.2",
            location="Chennai",
        )
        with self.assertRaises(ValidationError) as caught:
            duplicate.full_clean()
        self.assertIn("device_id", caught.exception.message_dict)

    def test_str_shows_the_name_and_the_device_id(self):
        self.assertEqual(str(make_device()), "Chennai-Core-Router (RTR-001)")

    def test_choices_use_the_documented_values(self):
        self.assertEqual(Device.DeviceType.values, ["Router", "Switch", "Server"])
        self.assertEqual(Device.Status.values, ["Online", "Offline"])

    def test_values_outside_the_choices_are_rejected(self):
        device = Device(
            device_id="X-1",
            device_name="Odd device",
            device_type="Firewall",
            ip_address="10.0.0.9",
            status="Unknown",
            location="Chennai",
        )
        with self.assertRaises(ValidationError) as caught:
            device.full_clean()
        self.assertEqual(
            set(caught.exception.message_dict), {"device_type", "status"}
        )

    def test_an_invalid_ip_address_is_rejected(self):
        for bad_address in ("10.0.0.256", "not-an-ip"):
            with self.subTest(ip_address=bad_address):
                device = Device(
                    device_id="X-1",
                    device_name="Odd device",
                    device_type=Device.DeviceType.SWITCH,
                    ip_address=bad_address,
                    location="Chennai",
                )
                with self.assertRaises(ValidationError) as caught:
                    device.full_clean()
                self.assertEqual(list(caught.exception.message_dict), ["ip_address"])


class DeviceAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # No password is set: the tests sign in with force_login(), so no credentials exist.
        cls.superuser = get_user_model().objects.create_superuser(username="test-admin")

    def setUp(self):
        self.client.force_login(self.superuser)
        self.changelist_url = reverse("admin:devices_device_changelist")

    def changelist_ids(self, **query):
        response = self.client.get(self.changelist_url, query)
        self.assertEqual(response.status_code, 200)
        return [device.device_id for device in response.context["cl"].result_list]

    def test_device_is_registered_with_the_admin_site(self):
        self.assertTrue(admin.site.is_registered(Device))
        self.assertIsInstance(admin.site.get_model_admin(Device), DeviceAdmin)

    def test_the_admin_index_offers_add_and_change_for_devices(self):
        response = self.client.get(reverse("admin:index"))
        self.assertContains(response, "Devices")
        self.assertContains(response, reverse("admin:devices_device_add"))
        self.assertContains(response, self.changelist_url)

    def test_changelist_is_ordered_by_device_id(self):
        make_device(device_id="SRV-002", device_name="App", ip_address="10.0.3.2")
        make_device(device_id="RTR-001")
        make_device(device_id="SW-001", device_name="Core", ip_address="10.0.2.1")
        self.assertEqual(self.changelist_ids(), ["RTR-001", "SRV-002", "SW-001"])

    def test_changelist_shows_the_configured_columns(self):
        make_device()
        response = self.client.get(self.changelist_url)
        for heading in ("Device ID", "Device name", "Device type", "IP address", "Status", "Location"):
            self.assertContains(response, heading)

    def test_search_matches_id_name_and_ip_address(self):
        make_device(device_id="RTR-001", device_name="Chennai-Core-Router", ip_address="10.0.0.1")
        make_device(device_id="SW-002", device_name="Mumbai-Access-Switch", ip_address="10.0.2.2", location="Coimbatore")
        searches = {
            "rtr-001": ["RTR-001"],  # device ID, any case
            "access": ["SW-002"],  # part of the device name
            "10.0.2.2": ["SW-002"],  # IP address
            "Coimbatore": [],  # a location only: the admin does not search it
        }
        for term, expected in searches.items():
            with self.subTest(search=term):
                self.assertEqual(self.changelist_ids(q=term), expected)

    def test_filters_by_device_type_and_status(self):
        make_device(device_id="RTR-001")
        make_device(device_id="SW-001", device_type="Switch", ip_address="10.0.2.1", status="Offline")
        self.assertEqual(self.changelist_ids(device_type__exact="Switch"), ["SW-001"])
        self.assertEqual(self.changelist_ids(status__exact="Online"), ["RTR-001"])
        self.assertEqual(self.changelist_ids(device_type__exact="Switch", status__exact="Online"), [])

    def test_admin_can_add_change_and_delete_a_device(self):
        form = {
            "device_id": "SW-001",
            "device_name": "Mumbai-Access-Switch",
            "device_type": "Switch",
            "ip_address": "10.0.2.1",
            "status": "Online",
            "location": "Mumbai",
        }
        added = self.client.post(reverse("admin:devices_device_add"), form)
        self.assertRedirects(added, self.changelist_url)
        device = Device.objects.get(device_id="SW-001")

        change_url = reverse("admin:devices_device_change", args=[device.pk])
        changed = self.client.post(change_url, {**form, "status": "Offline"})
        self.assertRedirects(changed, self.changelist_url)
        device.refresh_from_db()
        self.assertEqual(device.status, Device.Status.OFFLINE)

        delete_url = reverse("admin:devices_device_delete", args=[device.pk])
        deleted = self.client.post(delete_url, {"post": "yes"})
        self.assertRedirects(deleted, self.changelist_url)
        self.assertFalse(Device.objects.exists())

    def test_admin_rejects_a_duplicate_device_id(self):
        make_device()
        form = {
            "device_id": "RTR-001",
            "device_name": "Another router",
            "device_type": "Router",
            "ip_address": "10.0.0.2",
            "status": "Online",
            "location": "Chennai",
        }
        response = self.client.post(reverse("admin:devices_device_add"), form)
        self.assertEqual(response.status_code, 200)  # the form is shown again with the error
        self.assertContains(response, "already exists")
        self.assertEqual(Device.objects.count(), 1)

    def test_anonymous_visitors_are_sent_to_the_login_page(self):
        self.client.logout()
        response = self.client.get(self.changelist_url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("admin:login"), response["Location"])


def make_inventory():
    """Six devices, created in this order (so the newest is SRV-002).

    3 online and 3 offline; locations Chennai, Bengaluru and Mumbai.
    """
    return [
        make_device(device_id="RTR-001", device_name="Chennai-Core-Router", device_type="Router", ip_address="10.80.1.1", location="Chennai"),
        make_device(device_id="RTR-002", device_name="Bengaluru-Edge-Router", device_type="Router", ip_address="10.80.1.2", location="Bengaluru", status="Offline"),
        make_device(device_id="SW-001", device_name="Chennai-Access-Switch", device_type="Switch", ip_address="10.80.2.1", location="Chennai"),
        make_device(device_id="SW-002", device_name="Mumbai-Floor-Switch", device_type="Switch", ip_address="10.80.2.2", location="Mumbai", status="Offline"),
        make_device(device_id="SRV-001", device_name="Bengaluru-App-Server", device_type="Server", ip_address="10.80.3.1", location="Bengaluru"),
        make_device(device_id="SRV-002", device_name="Chennai-Backup-Server", device_type="Server", ip_address="10.80.3.2", location="Chennai", status="Offline"),
    ]


def dashboard_numbers(response):
    """The four summary cards as numbers: total, online, offline, locations."""
    return [int(n) for n in re.findall(r'<dd class="stat-card__value">(\d+)</dd>', response.content.decode())]


def listed_ids(response):
    """The device IDs in the inventory table, in the order they are shown."""
    return [device.device_id for device in response.context["devices"]]


class DashboardViewTests(TestCase):
    def setUp(self):
        self.url = reverse("devices:dashboard")

    def test_dashboard_is_the_site_root_and_extends_the_base_template(self):
        self.assertEqual(self.url, "/")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        for template in ("devices/dashboard.html", "devices/base.html", "devices/_inventory.html"):
            self.assertTemplateUsed(response, template)

    def test_an_empty_database_shows_zero_everywhere(self):
        response = self.client.get(self.url)
        self.assertEqual(dashboard_numbers(response), [0, 0, 0, 0])
        self.assertEqual(response.context["counts"], {"total": 0, "online": 0, "offline": 0, "locations": 0})

    def test_counts_are_calculated_from_the_database(self):
        make_inventory()
        self.assertEqual(dashboard_numbers(self.client.get(self.url)), [6, 3, 3, 3])

    def test_counts_follow_the_data_and_are_not_hardcoded(self):
        make_inventory()
        make_device(device_id="SRV-003", device_name="Hyderabad-File-Server", device_type="Server", ip_address="10.80.3.3", location="Hyderabad")
        Device.objects.filter(device_id="RTR-002").update(status=Device.Status.ONLINE)
        self.assertEqual(dashboard_numbers(self.client.get(self.url)), [7, 5, 2, 4])

    def test_locations_counts_each_location_once(self):
        make_device(device_id="A-1", location="Chennai")
        make_device(device_id="A-2", ip_address="10.0.0.2", location="Chennai")
        make_device(device_id="A-3", ip_address="10.0.0.3", location="Mumbai")
        self.assertEqual(dashboard_numbers(self.client.get(self.url))[3], 2)

    def test_the_green_dot_only_appears_when_something_is_online(self):
        self.assertNotContains(self.client.get(self.url), "stat-card__note--green")
        make_device()
        self.assertContains(self.client.get(self.url), "stat-card__note--green")

    def test_summary_counts_ignore_the_filters(self):
        make_inventory()
        response = self.client.get(self.url, {"status": "Offline"})
        self.assertEqual(dashboard_numbers(response), [6, 3, 3, 3])
        self.assertEqual(listed_ids(response), ["SRV-002", "SW-002", "RTR-002"])


class InventoryViewTests(TestCase):
    def setUp(self):
        make_inventory()
        self.url = reverse("devices:device_list")

    def filtered(self, **query):
        response = self.client.get(self.url, query)
        self.assertEqual(response.status_code, 200)
        return sorted(listed_ids(response))

    def test_inventory_is_served_at_devices_and_extends_the_base_template(self):
        self.assertEqual(self.url, "/devices/")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        for template in ("devices/device_list.html", "devices/base.html", "devices/_inventory.html"):
            self.assertTemplateUsed(response, template)
        self.assertEqual(self.client.get("/devices").status_code, 301)  # Django adds the slash

    def test_every_device_is_listed_with_all_of_its_fields(self):
        response = self.client.get(self.url)
        for device in Device.objects.all():
            for text in (
                device.device_id,
                device.device_name,
                device.device_type,
                device.ip_address,
                device.status,
                device.location,
                date_format(timezone.localtime(device.created_at), "M j, Y"),
            ):
                self.assertContains(response, text)
        self.assertContains(response, "6 total")

    def test_the_newest_devices_come_first(self):
        response = self.client.get(self.url)
        self.assertEqual(listed_ids(response), ["SRV-002", "SRV-001", "SW-002", "SW-001", "RTR-002", "RTR-001"])

    def test_each_row_links_to_its_admin_change_page(self):
        device = Device.objects.get(device_id="SW-001")
        change_url = reverse("admin:devices_device_change", args=[device.pk])
        self.assertContains(self.client.get(self.url), f'href="{change_url}"')

    def test_search_matches_name_id_ip_address_and_location(self):
        make_device(device_id="LAB-1", device_name="Lab-Probe", ip_address="10.9.9.9", location="Coimbatore")
        searches = {
            "core": ["RTR-001"],  # part of a name
            "BACKUP": ["SRV-002"],  # name, in capitals
            "sw-00": ["SW-001", "SW-002"],  # device ID
            "10.80.3": ["SRV-001", "SRV-002"],  # part of an IP address
            "10.80.2.2": ["SW-002"],  # a whole IP address
            "coimbatore": ["LAB-1"],  # a location that is not in the name
            "bengaluru": ["RTR-002", "SRV-001"],
        }
        for term, expected in searches.items():
            with self.subTest(search=term):
                self.assertEqual(self.filtered(q=term), expected)

    def test_every_word_of_a_search_must_match(self):
        self.assertEqual(self.filtered(q="chennai server"), ["SRV-002"])
        self.assertEqual(self.filtered(q="chennai mumbai"), [])

    def test_a_blank_search_shows_every_device(self):
        self.assertEqual(len(self.filtered(q="")), 6)
        self.assertEqual(len(self.filtered(q="   ")), 6)

    def test_search_text_is_matched_literally(self):
        for text in ("%", "_", "'; DROP TABLE devices_device; --"):
            with self.subTest(search=text):
                self.assertEqual(self.filtered(q=text), [])
        self.assertEqual(Device.objects.count(), 6)

    def test_search_text_is_escaped_in_the_page(self):
        response = self.client.get(self.url, {"q": '"><script>alert(1)</script>'})
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_filter_by_device_type(self):
        self.assertEqual(self.filtered(device_type="Switch"), ["SW-001", "SW-002"])

    def test_filter_by_status(self):
        self.assertEqual(self.filtered(status="Offline"), ["RTR-002", "SRV-002", "SW-002"])
        self.assertEqual(self.filtered(status="Online"), ["RTR-001", "SRV-001", "SW-001"])

    def test_filters_combine_with_each_other_and_with_the_search(self):
        self.assertEqual(self.filtered(device_type="Server", status="Offline"), ["SRV-002"])
        self.assertEqual(self.filtered(q="chennai", status="Online"), ["RTR-001", "SW-001"])
        self.assertEqual(self.filtered(q="chennai", device_type="Router", status="Offline"), [])

    def test_the_form_keeps_the_values_that_were_applied(self):
        response = self.client.get(self.url, {"q": "chennai", "device_type": "Server", "status": "Offline"})
        self.assertContains(response, 'value="chennai"')
        self.assertContains(response, '<option value="Server" selected>Server</option>', html=True)
        self.assertContains(response, '<option value="Offline" selected>Offline</option>', html=True)
        self.assertContains(response, "1 of 6")  # the pill counts the matches against the total
        self.assertContains(response, "Clear filters")

    def test_clear_filters_is_only_offered_when_a_filter_is_in_the_address(self):
        self.assertNotContains(self.client.get(self.url), "Clear filters")

    def test_the_filter_form_sends_a_get_request(self):
        self.assertContains(self.client.get(self.url), '<form class="filters" method="get"')

    def test_unknown_filter_values_are_ignored(self):
        response = self.client.get(self.url, {"status": "Hacked", "device_type": "Firewall", "other": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(listed_ids(response)), 6)
        self.assertContains(response, "were not recognised")

    def test_valid_filters_still_apply_when_another_one_is_invalid(self):
        self.assertEqual(self.filtered(status="Hacked", device_type="Switch"), ["SW-001", "SW-002"])

    def test_an_overlong_search_is_ignored(self):
        response = self.client.get(self.url, {"q": "x" * 101})
        self.assertEqual(len(listed_ids(response)), 6)
        self.assertContains(response, "were not recognised")


class EmptyStateTests(TestCase):
    def test_an_empty_inventory_invites_you_to_add_a_device(self):
        for name in ("devices:dashboard", "devices:device_list"):
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertContains(response, "No devices yet")
                self.assertContains(response, "python manage.py seed_devices")
                self.assertContains(response, reverse("admin:devices_device_add"))
                self.assertNotContains(response, "<table")

    def test_filters_that_match_nothing_show_a_different_message(self):
        make_device()
        response = self.client.get(reverse("devices:device_list"), {"q": "zzz"})
        self.assertContains(response, "No devices match your filters")
        self.assertContains(response, "clear the filters")
        self.assertNotContains(response, "No devices yet")
        self.assertNotContains(response, "<table")


class ReadOnlyTests(TestCase):
    def test_the_pages_only_accept_get_and_head(self):
        for name in ("devices:dashboard", "devices:device_list"):
            url = reverse(name)
            self.assertEqual(self.client.head(url).status_code, 200)
            for method in ("post", "put", "patch", "delete"):
                with self.subTest(url=url, method=method):
                    self.assertEqual(getattr(self.client, method)(url).status_code, 405)
        self.assertFalse(Device.objects.exists())

    def test_filtering_never_changes_the_database(self):
        make_inventory()
        before = list(Device.objects.order_by("id").values())
        for query in ({"q": "chennai"}, {"status": "Offline"}, {"device_type": "Router", "q": "x"}, {"status": "Hacked"}):
            self.client.get(reverse("devices:device_list"), query)
            self.client.get(reverse("devices:dashboard"), query)
        self.assertEqual(list(Device.objects.order_by("id").values()), before)


class NavigationTests(TestCase):
    def test_add_device_links_to_the_admin_add_page_on_both_pages(self):
        add_url = reverse("admin:devices_device_add")
        self.assertEqual(add_url, "/admin/devices/device/add/")
        for name in ("devices:dashboard", "devices:device_list"):
            with self.subTest(page=name):
                self.assertContains(self.client.get(reverse(name)), f'href="{add_url}"')

    def test_the_add_device_link_reaches_a_working_admin_form(self):
        add_url = reverse("admin:devices_device_add")
        self.assertRedirects(self.client.get(add_url), f"{reverse('admin:login')}?next={add_url}")
        self.client.force_login(get_user_model().objects.create_superuser(username="test-admin"))
        response = self.client.get(add_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="device_id"')

    def test_the_sidebar_links_to_every_page_and_marks_the_current_one(self):
        dashboard = self.client.get(reverse("devices:dashboard")).content.decode()
        device_list = self.client.get(reverse("devices:device_list")).content.decode()
        for html in (dashboard, device_list):
            for target in ("devices:dashboard", "devices:device_list", "admin:index"):
                self.assertIn(f'href="{reverse(target)}"', html)
        self.assertRegex(dashboard, r'href="/"[^>]*aria-current="page"')
        self.assertNotRegex(dashboard, r'href="/devices/"[^>]*aria-current="page"')
        self.assertRegex(device_list, r'href="/devices/"[^>]*aria-current="page"')
        self.assertNotRegex(device_list, r'href="/"[^>]*aria-current="page"')

    def test_the_sidebar_badge_shows_the_total_even_when_filtered(self):
        make_inventory()
        response = self.client.get(reverse("devices:device_list"), {"status": "Offline"})
        self.assertContains(response, '<span class="nav__badge">6</span>', html=True)

    def test_the_stylesheet_is_linked_and_exists(self):
        self.assertContains(self.client.get(reverse("devices:dashboard")), "/static/devices/css/netpulse.css")
        self.assertIsNotNone(finders.find("devices/css/netpulse.css"))


def run_seed():
    """Run `python manage.py seed_devices` and return what it printed."""
    output = StringIO()
    call_command("seed_devices", stdout=output)
    return output.getvalue()


def stored(device):
    """A device's row as a dict, to compare before and after a command ran."""
    return Device.objects.filter(pk=device.pk).values().get()


class SeedDataTests(TestCase):
    """The 15 predefined devices, checked without touching the database."""

    def test_the_mix_of_types_statuses_and_locations(self):
        self.assertEqual(len(DEMO_DEVICES), 15)
        self.assertEqual(Counter(row[2] for row in DEMO_DEVICES), {"Router": 5, "Switch": 5, "Server": 5})
        self.assertEqual(Counter(row[4] for row in DEMO_DEVICES), {"Online": 11, "Offline": 4})
        self.assertEqual(
            {row[5] for row in DEMO_DEVICES},
            {"Chennai", "Bengaluru", "Hyderabad", "Coimbatore", "Mumbai"},
        )

    def test_ids_and_addresses_are_unique_and_the_addresses_are_private(self):
        self.assertEqual(len({row[0] for row in DEMO_DEVICES}), 15)
        addresses = [row[3] for row in DEMO_DEVICES]
        self.assertEqual(len(set(addresses)), 15)
        for address in addresses:
            with self.subTest(ip_address=address):
                self.assertTrue(ipaddress.ip_address(address).is_private)

    def test_every_demo_device_passes_model_validation(self):
        for device_id, device_name, device_type, ip_address, status, location in DEMO_DEVICES:
            with self.subTest(device=device_id):
                Device(
                    device_id=device_id,
                    device_name=device_name,
                    device_type=device_type,
                    ip_address=ip_address,
                    status=status,
                    location=location,
                ).full_clean()


class SeedDevicesCommandTests(TestCase):
    def test_the_first_run_creates_the_15_devices(self):
        output = run_seed()
        self.assertEqual(Device.objects.count(), 15)
        self.assertIn("Created: 15", output)
        self.assertIn("Already existed: 0", output)
        self.assertIn("Total devices now: 15 (11 online, 4 offline, 5 locations)", output)
        self.assertRegex(output, r"created\s+NP-DEMO-RTR-001\s+Chennai-Core-Router")

    def test_the_second_run_creates_nothing_and_changes_nothing(self):
        run_seed()
        before = list(Device.objects.order_by("id").values())  # includes created_at
        output = run_seed()
        self.assertIn("Created: 0", output)
        self.assertIn("Already existed: 15", output)
        self.assertEqual(list(Device.objects.order_by("id").values()), before)

    def test_the_dashboard_shows_15_11_4_5_after_seeding(self):
        run_seed()
        response = self.client.get(reverse("devices:dashboard"))
        self.assertEqual(dashboard_numbers(response), [15, 11, 4, 5])
        self.assertEqual(len(listed_ids(response)), 15)

    def test_your_own_records_are_preserved_and_the_totals_are_actual(self):
        mine = make_device(device_id="MY-1", device_name="My-Own-Router", ip_address="192.168.1.1", location="Pune")
        before = stored(mine)
        output = run_seed()
        self.assertEqual(stored(mine), before)
        self.assertEqual(Device.objects.count(), 16)
        self.assertIn("Total devices now: 16 (12 online, 4 offline, 6 locations)", output)
        self.assertEqual(dashboard_numbers(self.client.get(reverse("devices:dashboard"))), [16, 12, 4, 6])

    def test_a_record_that_uses_a_demo_id_is_never_overwritten(self):
        mine = make_device(
            device_id="NP-DEMO-RTR-001",
            device_name="Renamed By Me",
            device_type="Server",
            ip_address="192.168.7.7",
            status="Offline",
            location="Pune",
        )
        before = stored(mine)
        output = run_seed()
        self.assertEqual(stored(mine), before)
        self.assertEqual(Device.objects.count(), 15)  # my record plus the other 14
        self.assertIn("Created: 14", output)
        self.assertIn("Already existed: 1", output)
        self.assertRegex(output, r"existing\s+NP-DEMO-RTR-001\s+Renamed By Me \(left unchanged\)")

    def test_only_missing_devices_are_added_when_run_again(self):
        run_seed()
        Device.objects.filter(device_id="NP-DEMO-SW-002").delete()
        output = run_seed()
        self.assertIn("Created: 1", output)
        self.assertIn("Already existed: 14", output)
        self.assertEqual(Device.objects.count(), 15)

    def test_a_failure_part_way_through_adds_nothing(self):
        real_get_or_create = Device.objects.get_or_create
        calls = []

        def fail_on_the_eighth_device(**kwargs):
            calls.append(kwargs["device_id"])
            if len(calls) == 8:
                raise RuntimeError("simulated failure")
            return real_get_or_create(**kwargs)

        with patch.object(Device.objects, "get_or_create", side_effect=fail_on_the_eighth_device):
            with self.assertRaises(RuntimeError):
                run_seed()
        self.assertEqual(len(calls), 8)
        self.assertEqual(Device.objects.count(), 0)

    def test_the_seeded_devices_work_with_the_dashboard_search_and_filters(self):
        run_seed()
        url = reverse("devices:device_list")

        def ids(**query):
            return sorted(listed_ids(self.client.get(url, query)))

        self.assertEqual(len(ids(device_type="Router")), 5)
        self.assertEqual(len(ids(device_type="Switch")), 5)
        self.assertEqual(len(ids(device_type="Server")), 5)
        self.assertEqual(len(ids(status="Online")), 11)
        self.assertEqual(len(ids(status="Offline")), 4)
        self.assertEqual(len(ids(q="Chennai")), 3)  # one router, one switch, one server
        self.assertEqual(len(ids(q="10.80.3")), 5)  # the servers' addresses
        self.assertEqual(ids(q="backup"), ["NP-DEMO-SRV-005"])
        self.assertEqual(ids(device_type="Server", status="Offline"), ["NP-DEMO-SRV-003", "NP-DEMO-SRV-005"])

    def test_the_seeded_devices_work_with_admin_search_and_filters(self):
        run_seed()
        self.client.force_login(get_user_model().objects.create_superuser(username="test-admin"))
        url = reverse("admin:devices_device_changelist")

        def ids(**query):
            return [d.device_id for d in self.client.get(url, query).context["cl"].result_list]

        self.assertEqual(len(ids()), 15)
        self.assertEqual(ids()[:2], ["NP-DEMO-RTR-001", "NP-DEMO-RTR-002"])  # ordered by device ID
        self.assertEqual(len(ids(q="NP-DEMO-SW")), 5)  # device ID
        self.assertEqual(len(ids(q="10.80.1.")), 5)  # IP address
        self.assertEqual(len(ids(q="Mumbai")), 3)  # device name
        self.assertEqual(len(ids(status__exact="Offline")), 4)
        self.assertEqual(len(ids(device_type__exact="Server")), 5)
        self.assertEqual(ids(device_type__exact="Server", status__exact="Offline"), ["NP-DEMO-SRV-003", "NP-DEMO-SRV-005"])
