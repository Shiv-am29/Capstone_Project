import { LuChartColumn, LuInbox } from 'react-icons/lu'
import { capitalize, percentOf } from '../format'
import type { DeviceCounts } from '../types'
import { Panel } from './ui/Panel'
import { PanelHeader } from './ui/PanelHeader'
import { StateMessage } from './ui/StateMessage'
import { typeIcon } from './ui/typeIcons'

interface DeviceAnalyticsPanelProps {
  counts: DeviceCounts
}

// One horizontal stacked bar per device type: online (green) and offline (red) share
// of that type. Every number comes from GET /analytics/devices.
export function DeviceAnalyticsPanel({ counts }: DeviceAnalyticsPanelProps) {
  return (
    <Panel aria-labelledby="device-analytics-title" order={1}>
      <PanelHeader
        eyebrow="Device Breakdown"
        title="Device Analytics"
        titleId="device-analytics-title"
        icon={<LuChartColumn className="size-5" />}
      />

      {counts.total === 0 ? (
        <StateMessage role="status" icon={<LuInbox className="size-6 text-cyan-300" />}>
          <p>No devices to analyze yet. Use Add Device to register one.</p>
        </StateMessage>
      ) : (
        <ul className="space-y-6">
          {counts.by_type.map((row) => {
            const label = capitalize(row.device_type)
            const TypeIcon = typeIcon(row.device_type)
            return (
              <li key={row.device_type}>
                <div className="mb-2 flex items-center justify-between gap-3">
                  <span className="flex items-center gap-2 font-medium text-slate-100">
                    <TypeIcon className="size-4 text-cyan-300" />
                    {label}
                  </span>
                  <span className="text-sm font-semibold tabular-nums text-slate-200">{row.total}</span>
                </div>
                <div
                  className="flex h-3 overflow-hidden rounded-full bg-white/10"
                  role="img"
                  aria-label={`${label}: ${row.online} online, ${row.offline} offline`}
                >
                  <span
                    className="h-full origin-left animate-bar-grow bg-linear-to-r from-emerald-400 to-teal-300"
                    style={{ width: `${percentOf(row.online, row.total)}%` }}
                  />
                  <span
                    className="h-full origin-left animate-bar-grow bg-linear-to-r from-rose-400 to-orange-300"
                    style={{ width: `${percentOf(row.offline, row.total)}%` }}
                  />
                </div>
                <p className="mt-2.5 flex flex-wrap gap-x-5 gap-y-1 text-xs font-medium">
                  <span className="inline-flex items-center gap-1.5 text-emerald-300">
                    <span aria-hidden="true" className="size-2 rounded-full bg-emerald-400" />
                    {row.online} online
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-rose-300">
                    <span aria-hidden="true" className="size-2 rounded-full bg-rose-400" />
                    {row.offline} offline
                  </span>
                </p>
              </li>
            )
          })}
        </ul>
      )}
    </Panel>
  )
}
