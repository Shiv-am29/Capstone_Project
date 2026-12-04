import { DEVICE_TYPES, type DeviceType, type NewDevice } from './types'

// The same limits as the API (app/config.py), so the form explains a problem before the
// server has to reject it. The server still checks everything.
export const MAX_DEVICE_ID_LENGTH = 64
export const MAX_DEVICE_NAME_LENGTH = 100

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

// Unicode "control" characters: line breaks, tabs, NUL and the like (U+0000-001F, U+007F-009F).
function hasControlCharacter(value: string): boolean {
  return Array.from(value).some((character) => {
    const code = character.codePointAt(0) ?? 0
    return code < 0x20 || (code >= 0x7f && code <= 0x9f)
  })
}

// Characters, not UTF-16 units, so an emoji counts once, as it does on the server.
function characterCount(value: string): number {
  return Array.from(value).length
}

// Applies the same rules as POST /devices (text is trimmed first, as the server does).
export function parseDevice(values: FormValues): { device: NewDevice } | { errors: FieldErrors } {
  const device_id = values.device_id.trim()
  const name = values.name.trim()
  const ip_address = values.ip_address.trim()
  const errors: FieldErrors = {}

  if (!device_id) {
    errors.device_id = 'Device ID is required.'
  } else if (characterCount(device_id) > MAX_DEVICE_ID_LENGTH) {
    errors.device_id = `Device ID must be at most ${MAX_DEVICE_ID_LENGTH} characters.`
  } else if (device_id.includes('/')) {
    errors.device_id = 'Device ID cannot contain "/".'
  } else if (hasControlCharacter(device_id)) {
    errors.device_id = 'Device ID cannot contain control characters such as line breaks.'
  }

  if (!name) {
    errors.name = 'Device name is required.'
  } else if (characterCount(name) > MAX_DEVICE_NAME_LENGTH) {
    errors.name = `Device name must be at most ${MAX_DEVICE_NAME_LENGTH} characters.`
  } else if (hasControlCharacter(name)) {
    errors.name = 'Device name cannot contain control characters such as line breaks.'
  }
  if (!isDeviceType(values.device_type)) errors.device_type = 'Select a device type.'
  if (!ip_address) {
    errors.ip_address = 'IP address is required.'
  } else if (!isValidIPv4(ip_address)) {
    errors.ip_address = 'Enter a valid IPv4 address, for example 192.168.80.10.'
  }

  if (Object.keys(errors).length > 0 || !isDeviceType(values.device_type)) return { errors }
  return { device: { device_id, name, device_type: values.device_type, ip_address } }
}
