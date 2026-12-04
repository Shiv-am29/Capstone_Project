import { useCallback, useRef, useState } from 'react'
import type { IconType } from 'react-icons'
import {
  LuActivity,
  LuEye,
  LuInbox,
  LuList,
  LuLogOut,
  LuPlus,
  LuSearchX,
  LuShieldCheck,
  LuTriangleAlert,
  LuUserRound,
} from 'react-icons/lu'
import { ApiError, updateDeviceStatus } from './api'
import { useAuth } from './auth/useAuth'
import type { UserProfile, UserRole } from './auth/types'
import { AddDeviceDialog } from './components/AddDeviceDialog'
import { AnalyticsSection } from './components/AnalyticsSection'
import { DeviceTable } from './components/DeviceTable'
import { FilterBar } from './components/FilterBar'
import { Notice, type NoticeTone } from './components/Notice'
import { SummaryCards } from './components/SummaryCards'
import { Panel } from './components/ui/Panel'
import { PanelHeader } from './components/ui/PanelHeader'
import { Spinner } from './components/ui/Spinner'
import { StateMessage } from './components/ui/StateMessage'
import { buttonClasses } from './components/ui/styles'
import { describeStatusError, isAbortError } from './errors'
import { deviceCount } from './format'
import { NO_FILTERS, hasActiveFilters } from './filters'
import { useAnalytics } from './hooks/useAnalytics'
import { useDebouncedValue } from './hooks/useDebouncedValue'
import { useDevices } from './hooks/useDevices'
import { summarizeDevices } from './summary'
import type { Device, DeviceFilters } from './types'

const SEARCH_DELAY_MS = 300

const ROLE_BADGES: Record<UserRole, { label: string; Icon: IconType; className: string }> = {
  admin: { label: 'Admin', Icon: LuShieldCheck, className: 'bg-violet-400/15 text-violet-200 ring-violet-300/30' },
  viewer: { label: 'Viewer', Icon: LuEye, className: 'bg-sky-400/15 text-sky-200 ring-sky-300/30' },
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
  const badge = ROLE_BADGES[user.role]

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
    <div className="pb-16">
      <header className="border-b border-white/10 bg-ink-950/60 backdrop-blur-xl sm:sticky sm:top-0 sm:z-30">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <div
              aria-hidden="true"
              className="grid size-11 shrink-0 place-items-center rounded-2xl bg-linear-to-br from-cyan-400 via-indigo-500 to-fuchsia-500 text-white shadow-lg shadow-indigo-500/40"
            >
              <LuActivity className="size-6" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-white">NetPulse</h1>
              <p className="text-xs text-slate-300">Network Monitoring Dashboard</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {canManage && (
              <button type="button" className={buttonClasses('primary')} onClick={() => setAdding(true)}>
                <LuPlus className="size-4" />
                Add Device
              </button>
            )}
            <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-white/[0.05] py-1.5 pl-3.5 pr-1.5">
              <LuUserRound className="size-4 text-slate-400" />
              <span className="text-sm font-medium text-white">{user.username}</span>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ${badge.className}`}
              >
                <badge.Icon className="size-3" />
                {badge.label}
              </span>
              <button type="button" className={buttonClasses('ghost', 'sm')} onClick={logout}>
                <LuLogOut className="size-4" />
                Sign out
              </button>
            </div>
          </div>
        </div>
      </header>

      {/* The live region stays mounted so a new message is announced when it appears. */}
      <div role="status" className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {notice && <Notice message={notice.message} tone={notice.tone} onDismiss={dismissNotice} />}
      </div>

      <main className="mx-auto mt-6 max-w-7xl space-y-6 px-4 sm:px-6 lg:px-8">
        <SummaryCards summary={summary} />

        <AnalyticsSection
          analytics={analytics.analytics}
          loading={analytics.loading}
          error={analytics.error}
          onRetry={analytics.reload}
        />

        <Panel aria-labelledby="inventory-title" aria-busy={loading} order={3}>
          <PanelHeader eyebrow="Overview" title="Device Inventory" titleId="inventory-title" icon={<LuList className="size-5" />}>
            {devices && (
              <span
                className="rounded-full bg-white/10 px-3 py-1 text-sm font-medium text-slate-100 ring-1 ring-white/15"
                role="status"
              >
                {loading && filtered
                  ? 'Updating…'
                  : deviceCount(devices.length, inventory?.length ?? null, filtered)}
              </span>
            )}
          </PanelHeader>

          <FilterBar
            filters={filters}
            canClear={hasActiveFilters(filters)}
            searchRef={searchRef}
            onChange={setFilters}
            onClear={clearFilters}
          />

          {devices === null && loading && (
            <StateMessage role="status" icon={<Spinner className="size-6 text-cyan-300" />}>
              <p>Loading devices…</p>
            </StateMessage>
          )}

          {error && (
            <StateMessage tone="error" role="alert" icon={<LuTriangleAlert className="size-6 text-rose-300" />}>
              <p>{error}</p>
              <button type="button" className={buttonClasses('secondary')} onClick={reload}>
                Try again
              </button>
            </StateMessage>
          )}

          {devices && devices.length === 0 && !filtered && (
            <StateMessage role="status" icon={<LuInbox className="size-6 text-cyan-300" />}>
              <p>
                No devices have been registered yet.
                {canManage ? ' Use Add Device to register one.' : ''}
              </p>
            </StateMessage>
          )}

          {devices && devices.length === 0 && filtered && (
            <StateMessage role="status" icon={<LuSearchX className="size-6 text-cyan-300" />}>
              <p>No devices match your search or filters.</p>
              <button type="button" className={buttonClasses('secondary')} onClick={clearFilters}>
                Clear Filters
              </button>
            </StateMessage>
          )}

          {devices && devices.length > 0 && (
            <DeviceTable
              devices={devices}
              canManage={canManage}
              updatingId={updatingId}
              busy={loading && filtered}
              onToggleStatus={handleToggleStatus}
            />
          )}
        </Panel>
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
