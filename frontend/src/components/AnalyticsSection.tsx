import { LuTriangleAlert } from 'react-icons/lu'
import type { DeviceAnalytics } from '../types'
import { AlertAnalyticsPanel } from './AlertAnalyticsPanel'
import { DeviceAnalyticsPanel } from './DeviceAnalyticsPanel'
import { Panel } from './ui/Panel'
import { Spinner } from './ui/Spinner'
import { StateMessage } from './ui/StateMessage'
import { buttonClasses } from './ui/styles'

interface AnalyticsSectionProps {
  analytics: DeviceAnalytics | null
  loading: boolean
  error: string | null
  onRetry: () => void
}

// The two analytics panels side by side, with the loading and error states for the
// single GET /analytics/devices request that feeds them.
export function AnalyticsSection({ analytics, loading, error, onRetry }: AnalyticsSectionProps) {
  if (error) {
    return (
      <Panel aria-label="Analytics" order={1}>
        <StateMessage tone="error" role="alert" icon={<LuTriangleAlert className="size-6 text-rose-300" />}>
          <p>{error}</p>
          <button type="button" className={buttonClasses('secondary')} onClick={onRetry}>
            Try again
          </button>
        </StateMessage>
      </Panel>
    )
  }

  if (analytics === null) {
    return (
      <Panel aria-label="Analytics" aria-busy={loading} order={1}>
        <StateMessage role="status" icon={<Spinner className="size-6 text-cyan-300" />}>
          <p>Loading analytics…</p>
        </StateMessage>
      </Panel>
    )
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2 lg:items-start" aria-busy={loading}>
      <DeviceAnalyticsPanel counts={analytics.devices} />
      <AlertAnalyticsPanel alerts={analytics.alerts} />
    </div>
  )
}
