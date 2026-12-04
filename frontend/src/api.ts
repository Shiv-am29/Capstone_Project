import { NO_FILTERS } from './filters'
import type {
  Device,
  DeviceAlertCount,
  DeviceAnalytics,
  DeviceFilters,
  LatestAlert,
  NewDevice,
  TypeBreakdown,
} from './types'

const DEVICES_URL = '/devices'
const ANALYTICS_URL = '/analytics/devices'

export interface FieldProblem {
  field: string
  message: string
}

export class ApiError extends Error {
  readonly status: number
  readonly problems: FieldProblem[]

  constructor(status: number, message: string, problems: FieldProblem[] = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.problems = problems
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

// FastAPI reports 409 as {"detail": "<text>"} and 422 as
// {"detail": [{"loc": ["body", "<field>"], "msg": "<text>"}]}.
function toProblems(item: unknown): FieldProblem[] {
  if (typeof item !== 'object' || item === null) return []
  const { loc, msg } = item as { loc?: unknown; msg?: unknown }
  if (!Array.isArray(loc) || typeof msg !== 'string') return []
  return [{ field: String(loc[loc.length - 1]), message: msg.replace(/^Value error, /, '') }]
}

async function readApiError(response: Response, fallback: string): Promise<ApiError> {
  let detail: unknown
  try {
    detail = ((await response.json()) as { detail?: unknown }).detail
  } catch {
    // The body was not JSON; the status code is all there is to report.
  }
  if (typeof detail === 'string') return new ApiError(response.status, detail)
  if (Array.isArray(detail)) {
    const problems = detail.flatMap(toProblems)
    return new ApiError(response.status, problems[0]?.message ?? fallback, problems)
  }
  return new ApiError(response.status, fallback)
}

// The backend filters: only the selected values become query parameters.
function devicesUrl(filters: DeviceFilters): string {
  const params = new URLSearchParams()
  const search = filters.search.trim()
  if (search) params.set('search', search)
  if (filters.status) params.set('status', filters.status)
  if (filters.deviceType) params.set('device_type', filters.deviceType)
  const query = params.toString()
  return query ? `${DEVICES_URL}?${query}` : DEVICES_URL
}

// GET /devices returns the matching devices as a JSON list, sorted by device_id. With no
// filters (and no limit or offset) that is the whole inventory.
export async function fetchDevices(
  filters: DeviceFilters = NO_FILTERS,
  signal?: AbortSignal,
): Promise<Device[]> {
  const url = devicesUrl(filters)
  const response = await fetch(url, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) {
    throw await readApiError(response, `GET ${DEVICES_URL} failed with HTTP ${response.status}`)
  }

  const data: unknown = await response.json()
  if (!Array.isArray(data) || !data.every(isDevice)) {
    throw new Error(`GET ${DEVICES_URL} returned an unexpected payload`)
  }
  return data
}

// POST /devices answers 201 with the stored device, 409 for a duplicate device_id
// and 422 when a field is invalid.
export async function createDevice(device: NewDevice, signal?: AbortSignal): Promise<Device> {
  const response = await fetch(DEVICES_URL, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(device),
    signal,
  })
  if (!response.ok) {
    throw await readApiError(response, `POST ${DEVICES_URL} failed with HTTP ${response.status}`)
  }

  const created: unknown = await response.json()
  if (!isDevice(created)) {
    throw new Error(`POST ${DEVICES_URL} returned an unexpected payload`)
  }
  return created
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value >= 0
}

function isListOf<T>(value: unknown, guard: (item: unknown) => item is T): value is T[] {
  return Array.isArray(value) && value.every(guard)
}

function isTypeBreakdown(value: unknown): value is TypeBreakdown {
  return (
    isRecord(value) &&
    typeof value.device_type === 'string' &&
    isCount(value.total) &&
    isCount(value.online) &&
    isCount(value.offline)
  )
}

function isDeviceAlertCount(value: unknown): value is DeviceAlertCount {
  return (
    isRecord(value) &&
    typeof value.device_id === 'string' &&
    typeof value.device_name === 'string' &&
    isCount(value.alert_count)
  )
}

function isLatestAlert(value: unknown): value is LatestAlert {
  return (
    isRecord(value) &&
    isCount(value.id) &&
    typeof value.device_id === 'string' &&
    typeof value.device_name === 'string' &&
    typeof value.message === 'string' &&
    typeof value.timestamp === 'string'
  )
}

function isDeviceAnalytics(value: unknown): value is DeviceAnalytics {
  if (!isRecord(value)) return false
  const { devices, alerts } = value
  if (!isRecord(devices) || !isRecord(alerts)) return false
  return (
    isCount(devices.total) &&
    isCount(devices.online) &&
    isCount(devices.offline) &&
    isCount(devices.offline_without_alerts) &&
    isCount(devices.needing_attention) &&
    isListOf(devices.by_type, isTypeBreakdown) &&
    isCount(alerts.total) &&
    isCount(alerts.devices_without_alerts) &&
    isListOf(alerts.per_device, isDeviceAlertCount) &&
    isListOf(alerts.repeated_devices, isDeviceAlertCount) &&
    isListOf(alerts.latest, isLatestAlert)
  )
}

// GET /analytics/devices: read-only device and alert analytics computed by the database.
export async function fetchDeviceAnalytics(signal?: AbortSignal): Promise<DeviceAnalytics> {
  const response = await fetch(ANALYTICS_URL, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) {
    throw await readApiError(response, `GET ${ANALYTICS_URL} failed with HTTP ${response.status}`)
  }

  const data: unknown = await response.json()
  if (!isDeviceAnalytics(data)) {
    throw new Error(`GET ${ANALYTICS_URL} returned an unexpected payload`)
  }
  return data
}
