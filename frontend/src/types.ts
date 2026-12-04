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
