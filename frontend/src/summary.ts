import type { Device, DeviceSummary } from './types'

export function summarizeDevices(devices: readonly Device[]): DeviceSummary {
  return {
    total: devices.length,
    online: devices.filter((device) => device.status === 'online').length,
    offline: devices.filter((device) => device.status === 'offline').length,
  }
}
