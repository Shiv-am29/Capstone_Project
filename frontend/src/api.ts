import type { Device } from './types'

const DEVICES_URL = '/devices'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number) {
    super(`GET ${DEVICES_URL} failed with HTTP ${status}`)
    this.name = 'ApiError'
    this.status = status
  }
}

function isDevice(value: unknown): value is Device {
  if (typeof value !== 'object' || value === null) return false
  const device = value as Record<string, unknown>
  return (
    typeof device.device_id === 'string' &&
    typeof device.name === 'string' &&
    typeof device.device_type === 'string' &&
    typeof device.ip_address === 'string' &&
    (device.status === 'online' || device.status === 'offline')
  )
}

// GET /devices returns every device as a JSON list (no limit or offset given).
export async function fetchDevices(signal?: AbortSignal): Promise<Device[]> {
  const response = await fetch(DEVICES_URL, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) throw new ApiError(response.status)

  const data: unknown = await response.json()
  if (!Array.isArray(data) || !data.every(isDevice)) {
    throw new Error(`GET ${DEVICES_URL} returned an unexpected payload`)
  }
  return data
}
