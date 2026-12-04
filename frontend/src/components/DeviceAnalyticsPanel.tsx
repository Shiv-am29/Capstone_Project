import { capitalize, percentOf } from '../format'
import type { DeviceCounts } from '../types'

interface DeviceAnalyticsPanelProps {
  counts: DeviceCounts
}

// One horizontal stacked bar per device type: online (green) and offline (red) share
// of that type. Every number comes from GET /analytics/devices.
export function DeviceAnalyticsPanel({ counts }: DeviceAnalyticsPanelProps) {
  return (
    <section className="panel" aria-labelledby="device-analytics-title">
      <div className="panel__header">
        <div>
          <p className="panel__eyebrow">Device Breakdown</p>
          <h2 id="device-analytics-title">Device Analytics</h2>
        </div>
      </div>

      {counts.total === 0 ? (
        <p className="panel__message" role="status">
          No devices to analyze yet. Use Add Device to register one.
        </p>
      ) : (
        <ul className="breakdown">
          {counts.by_type.map((row) => {
            const label = capitalize(row.device_type)
            return (
              <li className="breakdown__row" key={row.device_type}>
                <div className="breakdown__head">
                  <span className="breakdown__label">{label}</span>
                  <span className="breakdown__total">{row.total}</span>
                </div>
                <div
                  className="bar"
                  role="img"
                  aria-label={`${label}: ${row.online} online, ${row.offline} offline`}
                >
                  <span className="bar__online" style={{ width: `${percentOf(row.online, row.total)}%` }} />
                  <span className="bar__offline" style={{ width: `${percentOf(row.offline, row.total)}%` }} />
                </div>
                <p className="breakdown__legend">
                  <span className="legend legend--online">{row.online} online</span>
                  <span className="legend legend--offline">{row.offline} offline</span>
                </p>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
