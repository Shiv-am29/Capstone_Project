import type { DeviceAnalytics } from '../types'
import { AlertAnalyticsPanel } from './AlertAnalyticsPanel'
import { DeviceAnalyticsPanel } from './DeviceAnalyticsPanel'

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
      <section className="panel analytics" aria-label="Analytics">
        <div className="panel__message panel__message--error" role="alert">
          <p>{error}</p>
          <button type="button" className="button" onClick={onRetry}>
            Try again
          </button>
        </div>
      </section>
    )
  }

  if (analytics === null) {
    return (
      <section className="panel analytics" aria-label="Analytics" aria-busy={loading}>
        <p className="panel__message" role="status">
          Loading analytics…
        </p>
      </section>
    )
  }

  return (
    <div className="analytics analytics--grid" aria-busy={loading}>
      <DeviceAnalyticsPanel counts={analytics.devices} />
      <AlertAnalyticsPanel alerts={analytics.alerts} />
    </div>
  )
}
