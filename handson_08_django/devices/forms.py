from django import forms

from .models import Device


class DeviceFilterForm(forms.Form):
    """The search box and the two drop-downs above the inventory table.

    The form is built from the query string (request.GET) and is only ever read:
    nothing here writes to the database. Values that are not valid choices are
    left out of ``cleaned_data`` instead of being used in a query.
    """

    q = forms.CharField(
        label="Search",
        required=False,
        max_length=100,
        widget=forms.TextInput(
            attrs={
                "type": "search",
                "placeholder": "Search by name, ID, IP or location",
                "autocomplete": "off",
            }
        ),
    )
    device_type = forms.ChoiceField(
        label="Device type",
        required=False,
        choices=[("", "All device types"), *Device.DeviceType.choices],
    )
    status = forms.ChoiceField(
        label="Status",
        required=False,
        choices=[("", "All statuses"), *Device.Status.choices],
    )
