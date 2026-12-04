export type DeviceStatus = 'online' | 'offline'

// Mirrors the FastAPI DeviceResponse. device_id is shown exactly as the API returns
// it (for example RTR-101 or a UUID); nothing here assumes its format.
export interface Device {
  device_id: string
  name: string
  device_type: string
  ip_address: string
  status: DeviceStatus
}

export interface DeviceSummary {
  total: number
  online: number
  offline: number
}
