import { formatTimestamp } from '../format'
import type { AlertAnalytics } from '../types'

interface AlertAnalyticsPanelProps {
  alerts: AlertAnalytics
}

// Alert totals, the devices with repeated alerts, and each device's newest alert.
// Every number comes from GET /analytics/devices.
export function AlertAnalyticsPanel({ alerts }: AlertAnalyticsPanelProps) {
  const repeated = alerts.repeated_devices

  return (
    <section className="panel" aria-labelledby="alert-analytics-title">
      <div className="panel__header">
        <div>
          <p className="panel__eyebrow">Alert Activity</p>
          <h2 id="alert-analytics-title">Alert Analytics</h2>
        </div>
      </div>

      <div className="analytics__body">
        <dl className="stats">
          <div className="stat">
            <dt>Total Alerts</dt>
            <dd>{alerts.total}</dd>
          </div>
          <div className="stat">
            <dt>Devices with Repeated Alerts</dt>
            <dd>{repeated.length}</dd>
          </div>
        </dl>

        {alerts.total === 0 ? (
          <p className="analytics__empty" role="status">
            No alerts have been recorded yet. An alert is created when an online device goes offline.
          </p>
        ) : (
          <>
            <h3>Repeated-Alert Devices</h3>
            {repeated.length === 0 ? (
              <p className="analytics__empty">No device has repeated alerts.</p>
            ) : (
              <div className="mini-table-scroll">
                <table className="mini-table">
                  <caption className="visually-hidden">Devices with repeated alerts</caption>
                  <thead>
                    <tr>
                      <th scope="col">Device ID</th>
                      <th scope="col">Device Name</th>
                      <th scope="col">Alerts</th>
                    </tr>
                  </thead>
                  <tbody>
                    {repeated.map((device) => (
                      <tr key={device.device_id}>
                        <th scope="row" className="mono">
                          {device.device_id}
                        </th>
                        <td>{device.device_name}</td>
                        <td>{device.alert_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <h3>Latest Alerts</h3>
            {alerts.latest.length === 0 ? (
              <p className="analytics__empty">No alerts from registered devices.</p>
            ) : (
              <ul className="alert-cards">
                {alerts.latest.map((alert) => (
                  <li className="alert-card" key={alert.id}>
                    <div className="alert-card__head">
                      <strong>{alert.device_name}</strong>
                      <time dateTime={alert.timestamp}>{formatTimestamp(alert.timestamp)}</time>
                    </div>
                    <p className="alert-card__message">{alert.message}</p>
                    <p className="alert-card__id mono">{alert.device_id}</p>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </section>
  )
}
