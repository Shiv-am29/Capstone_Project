import { LuPower, LuPowerOff } from 'react-icons/lu'
import type { Device, DeviceStatus } from '../types'
import { Spinner } from './ui/Spinner'
import { buttonClasses } from './ui/styles'
import { typeIcon } from './ui/typeIcons'

const STATUS_LABELS: Record<DeviceStatus, string> = {
  online: 'Online',
  offline: 'Offline',
}

// Class names are written out in full so Tailwind can find them.
const STATUS_STYLES: Record<DeviceStatus, { badge: string; dot: string }> = {
  online: {
    badge: 'bg-emerald-400/10 text-emerald-300 ring-emerald-300/25',
    dot: 'bg-emerald-400 shadow-[0_0_8px_2px_rgb(52_211_153/0.55)]',
  },
  offline: {
    badge: 'bg-rose-400/10 text-rose-300 ring-rose-300/25',
    dot: 'bg-rose-400 shadow-[0_0_8px_2px_rgb(251_113_133/0.45)]',
  },
}

interface DeviceTableProps {
  devices: readonly Device[]
  // Only admins see the Actions column. This is a convenience: the API enforces the role.
  canManage?: boolean
  // The device whose status change is in progress, if any.
  updatingId?: string | null
  // New results are loading: the rows on screen stay, a little dimmed, until they arrive.
  busy?: boolean
  onToggleStatus?: (device: Device) => void
}

export function DeviceTable({
  devices,
  canManage = false,
  updatingId = null,
  busy = false,
  onToggleStatus,
}: DeviceTableProps) {
  return (
    // Focusable so keyboard users can scroll the table on narrow screens.
    <div
      className={`overflow-x-auto rounded-xl border border-white/10 bg-ink-950/30 transition-opacity duration-200 [scrollbar-color:rgb(148_163_184/0.35)_transparent] [scrollbar-width:thin] ${busy ? 'opacity-60' : ''}`}
      role="region"
      aria-label="Device inventory table"
      tabIndex={0}
    >
      <table className="w-full min-w-[42rem] border-collapse text-left text-sm">
        <caption className="sr-only">Registered network devices</caption>
        <thead>
          <tr className="border-b border-white/10 bg-white/[0.04] text-xs uppercase tracking-wider text-slate-300">
            <th scope="col" className="px-4 py-3 font-semibold">
              Device ID
            </th>
            <th scope="col" className="px-4 py-3 font-semibold">
              Device Name
            </th>
            <th scope="col" className="px-4 py-3 font-semibold">
              Device Type
            </th>
            <th scope="col" className="px-4 py-3 font-semibold">
              IP Address
            </th>
            <th scope="col" className="px-4 py-3 font-semibold">
              Status
            </th>
            {canManage && (
              <th scope="col" className="px-4 py-3 font-semibold">
                Actions
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {devices.map((device, index) => {
            const next: DeviceStatus = device.status === 'online' ? 'offline' : 'online'
            const updating = updatingId === device.device_id
            const TypeIcon = typeIcon(device.device_type)
            const status = STATUS_STYLES[device.status]
            return (
              <tr
                key={device.device_id}
                className="animate-fade-in border-b border-white/5 transition-colors duration-200 last:border-0 hover:bg-white/[0.05]"
                style={{ animationDelay: `${Math.min(index, 12) * 35}ms` }}
              >
                <th scope="row" className="px-4 py-3 font-mono text-sm font-medium whitespace-nowrap text-slate-100">
                  {device.device_id}
                </th>
                <td className="min-w-44 px-4 py-3 font-medium text-white [overflow-wrap:anywhere]">{device.name}</td>
                <td className="px-4 py-3">
                  <span className="inline-flex items-center gap-1.5 rounded-lg bg-white/[0.06] px-2.5 py-1 text-xs font-medium capitalize text-slate-200 ring-1 ring-white/10">
                    <TypeIcon className="size-3.5 text-cyan-300" />
                    {device.device_type}
                  </span>
                </td>
                <td className="px-4 py-3 font-mono whitespace-nowrap text-slate-300">{device.ip_address}</td>
                <td className="px-4 py-3">
                  <span
                    className={`inline-flex items-center gap-2 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${status.badge}`}
                  >
                    <span aria-hidden="true" className={`size-2 rounded-full ${status.dot}`} />
                    {STATUS_LABELS[device.status]}
                  </span>
                </td>
                {canManage && (
                  <td className="px-4 py-3">
                    {/* The accessible name starts with the visible text (WCAG 2.5.3 Label in Name). */}
                    <button
                      type="button"
                      className={buttonClasses('secondary', 'sm')}
                      disabled={updatingId !== null}
                      aria-label={updating ? `Updating… ${device.name}` : `Mark ${next} ${device.name}`}
                      onClick={() => onToggleStatus?.(device)}
                    >
                      {updating ? (
                        <Spinner className="size-3.5" />
                      ) : next === 'offline' ? (
                        <LuPowerOff className="size-3.5" />
                      ) : (
                        <LuPower className="size-3.5" />
                      )}
                      {updating ? 'Updating…' : `Mark ${next}`}
                    </button>
                  </td>
                )}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
