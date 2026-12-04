import { useCallback, useRef, useState } from 'react'
import { ApiError, updateDeviceStatus } from './api'
import { useAuth } from './auth/useAuth'
import type { UserProfile, UserRole } from './auth/types'
import { AddDeviceDialog } from './components/AddDeviceDialog'
import { AnalyticsSection } from './components/AnalyticsSection'
import { DeviceTable } from './components/DeviceTable'
import { FilterBar } from './components/FilterBar'
import { Notice, type NoticeTone } from './components/Notice'
import { SummaryCards } from './components/SummaryCards'
import { describeStatusError, isAbortError } from './errors'
import { deviceCount } from './format'
import { NO_FILTERS, hasActiveFilters } from './filters'
import { useAnalytics } from './hooks/useAnalytics'
import { useDebouncedValue } from './hooks/useDebouncedValue'
import { useDevices } from './hooks/useDevices'
import { summarizeDevices } from './summary'
import type { Device, DeviceFilters } from './types'

const SEARCH_DELAY_MS = 300

const ROLE_LABELS: Record<UserRole, string> = {
  admin: 'Admin',
  viewer: 'Viewer',
}

interface NoticeState {
  message: string
  tone: NoticeTone
}

interface DashboardProps {
  user: UserProfile
}

// The signed-in dashboard. It is mounted only while a user is signed in, so none of its
// requests are made before authentication, and signing out unmounts it: the data on
// screen is dropped and the requests still running are cancelled.
export default function Dashboard({ user }: DashboardProps) {
  const { logout, refreshProfile } = useAuth()
  // Hiding the write controls from viewers is a convenience; the API refuses their
  // writes with 403 whatever the page shows.
  const canManage = user.role === 'admin'

  const [filters, setFilters] = useState<DeviceFilters>(NO_FILTERS)
  // Typing is sent to the backend once it pauses; the selects apply at once.
  const search = useDebouncedValue(filters.search.trim(), SEARCH_DELAY_MS)
  const applied: DeviceFilters = { ...filters, search }
  const filtered = hasActiveFilters(applied)

  const { inventory, devices, error, loading, reload } = useDevices(applied)
  const analytics = useAnalytics()
  const [adding, setAdding] = useState(false)
  const [notice, setNotice] = useState<NoticeState | null>(null)
  const [updatingId, setUpdatingId] = useState<string | null>(null)
  const searchRef = useRef<HTMLInputElement>(null)
  // The cards always describe the whole inventory, never the filtered rows.
  const summary = inventory ? summarizeDevices(inventory) : null
  const dismissNotice = useCallback(() => setNotice(null), [])

  function clearFilters() {
    setFilters(NO_FILTERS)
    searchRef.current?.focus() // the Clear Filters button is disabled once it has run
  }

  function refreshData() {
    reload() // refreshes the inventory table and the summary cards
    analytics.reload() // and the analytics, which count the change
  }

  function handleAdded(device: Device) {
    setAdding(false)
    setNotice({ message: `Added ${device.name} (${device.device_id}).`, tone: 'success' })
    refreshData()
  }

  async function handleToggleStatus(device: Device) {
    if (updatingId !== null) return
    const next = device.status === 'online' ? 'offline' : 'online'
    setUpdatingId(device.device_id)
    try {
      await updateDeviceStatus(device.device_id, next)
      setNotice({ message: `${device.name} (${device.device_id}) is now ${next}.`, tone: 'success' })
      refreshData()
    } catch (error: unknown) {
      if (isAbortError(error)) return // signed out while the request ran
      setNotice({ message: describeStatusError(error), tone: 'error' })
      if (error instanceof ApiError && error.status === 403) {
        // Not signed out: the token is fine, the role is not enough. Re-read the role so
        // the page stops offering controls the account no longer has.
        void refreshProfile()
      } else if (error instanceof ApiError && error.status === 404) {
        refreshData()
      }
    } finally {
      setUpdatingId(null)
    }
  }

  return (
    <div className="page">
      <header className="page__header">
        <div className="brand">
          <div className="brand__logo" aria-hidden="true">
            NP
          </div>
          <div>
            <h1>NetPulse</h1>
            <p className="brand__tagline">Network Monitoring Dashboard</p>
          </div>
        </div>
        <div className="page__actions">
          {canManage && (
            <button type="button" className="button button--primary" onClick={() => setAdding(true)}>
              <span aria-hidden="true">+</span> Add Device
            </button>
          )}
          <div className="user-menu">
            <div className="user-menu__who">
              <span className="user-menu__name">{user.username}</span>
              <span className={`role-badge role-badge--${user.role}`}>{ROLE_LABELS[user.role]}</span>
            </div>
            <button type="button" className="button button--secondary button--small" onClick={logout}>
              Sign out
            </button>
          </div>
        </div>
      </header>

      {/* The live region stays mounted so a new message is announced when it appears. */}
      <div role="status">
        {notice && <Notice message={notice.message} tone={notice.tone} onDismiss={dismissNotice} />}
      </div>

      <main>
        <SummaryCards summary={summary} />

        <AnalyticsSection
          analytics={analytics.analytics}
          loading={analytics.loading}
          error={analytics.error}
          onRetry={analytics.reload}
        />

        <section className="panel" aria-labelledby="inventory-title" aria-busy={loading}>
          <div className="panel__header">
            <div>
              <p className="panel__eyebrow">Overview</p>
              <h2 id="inventory-title">Device Inventory</h2>
            </div>
            {devices && (
              <span className="pill" role="status">
                {loading && filtered
                  ? 'Updating…'
                  : deviceCount(devices.length, inventory?.length ?? null, filtered)}
              </span>
            )}
          </div>

          <FilterBar
            filters={filters}
            canClear={hasActiveFilters(filters)}
            searchRef={searchRef}
            onChange={setFilters}
            onClear={clearFilters}
          />

          {devices === null && loading && (
            <p className="panel__message" role="status">
              Loading devices…
            </p>
          )}

          {error && (
            <div className="panel__message panel__message--error" role="alert">
              <p>{error}</p>
              <button type="button" className="button" onClick={reload}>
                Try again
              </button>
            </div>
          )}

          {devices && devices.length === 0 && !filtered && (
            <p className="panel__message" role="status">
              No devices have been registered yet.
              {canManage ? ' Use Add Device to register one.' : ''}
            </p>
          )}

          {devices && devices.length === 0 && filtered && (
            <div className="panel__message" role="status">
              <p>No devices match your search or filters.</p>
              <button type="button" className="button button--secondary" onClick={clearFilters}>
                Clear Filters
              </button>
            </div>
          )}

          {devices && devices.length > 0 && (
            <DeviceTable
              devices={devices}
              canManage={canManage}
              updatingId={updatingId}
              onToggleStatus={handleToggleStatus}
            />
          )}
        </section>
      </main>

      {adding && canManage && (
        <AddDeviceDialog
          onClose={() => setAdding(false)}
          onAdded={handleAdded}
          onForbidden={() => void refreshProfile()}
        />
      )}
    </div>
  )
}
