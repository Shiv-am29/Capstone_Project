"""Settings for paginated device listing and the analytics endpoint."""

DEFAULT_PAGE_SIZE = 10  # used when GET /devices has an offset but no limit
MAX_PAGE_SIZE = 100  # largest accepted `limit`

REPEATED_ALERT_THRESHOLD = 2  # a device with this many alerts or more is a repeat offender
LATEST_ALERT_LIMIT = 5  # latest-alert cards returned by GET /analytics/devices
