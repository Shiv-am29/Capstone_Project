export const DEVICE_TYPES = ['router', 'switch', 'server'] as const
export type DeviceType = (typeof DEVICE_TYPES)[number]

export const DEVICE_STATUSES = ['online', 'offline'] as const
export type DeviceStatus = (typeof DEVICE_STATUSES)[number]

// Mirrors the FastAPI DeviceResponse. device_id is shown exactly as the API returns
// it (for example RTR-101 or a UUID); nothing here assumes its format.
export interface Device {
  device_id: string
  name: string
  device_type: string
  ip_address: string
  status: DeviceStatus
}

// Body of POST /devices. status is optional on the server and defaults to online.
export interface NewDevice {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
}

// Search text and filters for GET /devices; '' means "All" (no filter).
export interface DeviceFilters {
  search: string
  status: DeviceStatus | ''
  deviceType: DeviceType | ''
}

export interface DeviceSummary {
  total: number
  online: number
  offline: number
}

// GET /analytics/devices: every number is computed by the database.
export interface TypeBreakdown {
  device_type: string
  total: number
  online: number
  offline: number
}

export interface DeviceCounts {
  total: number
  online: number
  offline: number
  offline_without_alerts: number
  needing_attention: number
  by_type: TypeBreakdown[]
}

export interface DeviceAlertCount {
  device_id: string
  device_name: string
  alert_count: number
}

export interface LatestAlert {
  id: number
  device_id: string
  device_name: string
  message: string
  timestamp: string // ISO 8601, UTC
}

export interface AlertAnalytics {
  total: number
  devices_without_alerts: number
  per_device: DeviceAlertCount[]
  repeated_devices: DeviceAlertCount[]
  latest: LatestAlert[]
}

export interface DeviceAnalytics {
  devices: DeviceCounts
  alerts: AlertAnalytics
}
