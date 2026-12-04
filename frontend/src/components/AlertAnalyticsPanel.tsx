import { LuBellRing, LuClock, LuRepeat, LuTriangleAlert } from 'react-icons/lu'
import { formatTimestamp } from '../format'
import type { AlertAnalytics } from '../types'
import { Panel } from './ui/Panel'
import { PanelHeader } from './ui/PanelHeader'

interface AlertAnalyticsPanelProps {
  alerts: AlertAnalytics
}

const WRAP = '[overflow-wrap:anywhere]' // long unbroken IDs and names wrap instead of widening the page

// Alert totals, the devices with repeated alerts, and each device's newest alert.
// Every number comes from GET /analytics/devices.
export function AlertAnalyticsPanel({ alerts }: AlertAnalyticsPanelProps) {
  const repeated = alerts.repeated_devices

  return (
    <Panel aria-labelledby="alert-analytics-title" order={2}>
      <PanelHeader
        eyebrow="Alert Activity"
        title="Alert Analytics"
        titleId="alert-analytics-title"
        icon={<LuBellRing className="size-5" />}
      />

      <div className="space-y-5">
        <dl className="grid grid-cols-2 gap-4">
          <div className="rounded-xl border border-white/10 bg-white/[0.04] p-4">
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-300">Total Alerts</dt>
            <dd className="mt-1 text-3xl font-bold tabular-nums text-white">{alerts.total}</dd>
          </div>
          <div className="rounded-xl border border-white/10 bg-white/[0.04] p-4">
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-300">Devices with Repeated Alerts</dt>
            <dd className="mt-1 text-3xl font-bold tabular-nums text-white">{repeated.length}</dd>
          </div>
        </dl>

        {alerts.total === 0 ? (
          <p className="rounded-xl border border-dashed border-white/15 px-4 py-6 text-center text-sm text-slate-300" role="status">
            No alerts have been recorded yet. An alert is created when an online device goes offline.
          </p>
        ) : (
          <>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <LuRepeat className="size-4 text-fuchsia-300" />
              Repeated-Alert Devices
            </h3>
            {repeated.length === 0 ? (
              <p className="text-sm text-slate-300">No device has repeated alerts.</p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-white/10">
                <table className="w-full border-collapse text-left text-sm">
                  <caption className="sr-only">Devices with repeated alerts</caption>
                  <thead>
                    <tr className="border-b border-white/10 bg-white/[0.04] text-xs uppercase tracking-wider text-slate-300">
                      <th scope="col" className="px-3 py-2.5 font-semibold">
                        Device ID
                      </th>
                      <th scope="col" className="px-3 py-2.5 font-semibold">
                        Device Name
                      </th>
                      <th scope="col" className="px-3 py-2.5 font-semibold">
                        Alerts
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {repeated.map((device) => (
                      <tr key={device.device_id} className="border-b border-white/5 last:border-0">
                        <th scope="row" className={`px-3 py-2.5 font-mono text-xs font-medium text-slate-100 ${WRAP}`}>
                          {device.device_id}
                        </th>
                        <td className={`px-3 py-2.5 text-slate-200 ${WRAP}`}>{device.device_name}</td>
                        <td className="px-3 py-2.5 font-semibold tabular-nums text-amber-300">{device.alert_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <LuClock className="size-4 text-cyan-300" />
              Latest Alerts
            </h3>
            {alerts.latest.length === 0 ? (
              <p className="text-sm text-slate-300">No alerts from registered devices.</p>
            ) : (
              <ul className="space-y-3">
                {alerts.latest.map((alert) => (
                  <li
                    className="rounded-xl border border-white/10 bg-white/[0.04] p-4 transition duration-200 hover:border-white/20 hover:bg-white/[0.07]"
                    key={alert.id}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
                      <strong className={`font-semibold text-white ${WRAP}`}>{alert.device_name}</strong>
                      <time dateTime={alert.timestamp} className="inline-flex items-center gap-1.5 text-xs text-slate-300">
                        <LuClock className="size-3.5" />
                        {formatTimestamp(alert.timestamp)}
                      </time>
                    </div>
                    <p className="mt-1.5 flex items-start gap-2 text-sm text-slate-300">
                      <LuTriangleAlert className="mt-0.5 size-4 shrink-0 text-amber-300" />
                      <span className={WRAP}>{alert.message}</span>
                    </p>
                    <p className={`mt-1.5 font-mono text-xs text-slate-300 ${WRAP}`}>{alert.device_id}</p>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </Panel>
  )
}
