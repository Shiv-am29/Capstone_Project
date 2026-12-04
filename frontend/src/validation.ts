import { DEVICE_TYPES, type DeviceType, type NewDevice } from './types'

// Form state: everything is text until it has been validated.
export interface FormValues {
  device_id: string
  name: string
  device_type: DeviceType | ''
  ip_address: string
}

export type FieldErrors = Partial<Record<keyof FormValues, string>>

// Four decimal octets from 0 to 255 without leading zeros, like the backend's
// ipaddress.IPv4Address check.
const OCTET = /^(0|[1-9]\d{0,2})$/

export function isValidIPv4(value: string): boolean {
  const octets = value.split('.')
  return octets.length === 4 && octets.every((octet) => OCTET.test(octet) && Number(octet) <= 255)
}

export function isDeviceType(value: string): value is DeviceType {
  return DEVICE_TYPES.some((type) => type === value)
}

// Applies the same rules as POST /devices (text is trimmed first, as the server does).
export function parseDevice(values: FormValues): { device: NewDevice } | { errors: FieldErrors } {
  const device_id = values.device_id.trim()
  const name = values.name.trim()
  const ip_address = values.ip_address.trim()
  const errors: FieldErrors = {}

  if (!device_id) errors.device_id = 'Device ID is required.'
  if (!name) errors.name = 'Device name is required.'
  if (!isDeviceType(values.device_type)) errors.device_type = 'Select a device type.'
  if (!ip_address) {
    errors.ip_address = 'IP address is required.'
  } else if (!isValidIPv4(ip_address)) {
    errors.ip_address = 'Enter a valid IPv4 address, for example 192.168.80.10.'
  }

  if (Object.keys(errors).length > 0 || !isDeviceType(values.device_type)) return { errors }
  return { device: { device_id, name, device_type: values.device_type, ip_address } }
}
