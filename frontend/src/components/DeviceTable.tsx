import type { Device, DeviceStatus } from '../types'

const STATUS_LABELS: Record<DeviceStatus, string> = {
  online: 'Online',
  offline: 'Offline',
}

interface DeviceTableProps {
  devices: readonly Device[]
  // Only admins see the Actions column. This is a convenience: the API enforces the role.
  canManage?: boolean
  // The device whose status change is in progress, if any.
  updatingId?: string | null
  onToggleStatus?: (device: Device) => void
}

export function DeviceTable({
  devices,
  canManage = false,
  updatingId = null,
  onToggleStatus,
}: DeviceTableProps) {
  return (
    // Focusable so keyboard users can scroll the table on narrow screens.
    <div className="table-scroll" role="region" aria-label="Device inventory table" tabIndex={0}>
      <table className="devices">
        <caption className="visually-hidden">Registered network devices</caption>
        <thead>
          <tr>
            <th scope="col">Device ID</th>
            <th scope="col">Device Name</th>
            <th scope="col">Device Type</th>
            <th scope="col">IP Address</th>
            <th scope="col">Status</th>
            {canManage && <th scope="col">Actions</th>}
          </tr>
        </thead>
        <tbody>
          {devices.map((device) => {
            const next: DeviceStatus = device.status === 'online' ? 'offline' : 'online'
            return (
              <tr key={device.device_id}>
                <th scope="row" className="mono">
                  {device.device_id}
                </th>
                <td className="devices__name">{device.name}</td>
                <td>
                  <span className="type-badge">{device.device_type}</span>
                </td>
                <td className="mono">{device.ip_address}</td>
                <td>
                  <span className={`status status--${device.status}`}>
                    {STATUS_LABELS[device.status]}
                  </span>
                </td>
                {canManage && (
                  <td>
                    <button
                      type="button"
                      className="button button--secondary button--small"
                      disabled={updatingId !== null}
                      aria-label={`Mark ${device.name} ${next}`}
                      onClick={() => onToggleStatus?.(device)}
                    >
                      {updatingId === device.device_id ? 'Updating…' : `Mark ${next}`}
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
