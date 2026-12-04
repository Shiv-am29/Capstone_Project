import type { IconType } from 'react-icons'
import { LuCpu, LuNetwork, LuRouter, LuServer } from 'react-icons/lu'

const TYPE_ICONS: Record<string, IconType> = {
  router: LuRouter,
  switch: LuNetwork,
  server: LuServer,
}

// The icon for a device type. A type this app does not know (the API may add one) gets a generic chip.
export function typeIcon(deviceType: string): IconType {
  return TYPE_ICONS[deviceType] ?? LuCpu
}
