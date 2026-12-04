import { useCallback, useRef, useState } from 'react'
import './App.css'
import { AddDeviceDialog } from './components/AddDeviceDialog'
import { AnalyticsSection } from './components/AnalyticsSection'
import { DeviceTable } from './components/DeviceTable'
import { FilterBar } from './components/FilterBar'
import { Notice } from './components/Notice'
import { SummaryCards } from './components/SummaryCards'
import { deviceCount } from './format'
import { NO_FILTERS, hasActiveFilters } from './filters'
import { useAnalytics } from './hooks/useAnalytics'
import { useDebouncedValue } from './hooks/useDebouncedValue'
import { useDevices } from './hooks/useDevices'
import { summarizeDevices } from './summary'
import type { Device, DeviceFilters } from './types'

const SEARCH_DELAY_MS = 300

export default function App() {
  const [filters, setFilters] = useState<DeviceFilters>(NO_FILTERS)
  // Typing is sent to the backend once it pauses; the selects apply at once.
  const search = useDebouncedValue(filters.search.trim(), SEARCH_DELAY_MS)
  const applied: DeviceFilters = { ...filters, search }
  const filtered = hasActiveFilters(applied)

  const { inventory, devices, error, loading, reload } = useDevices(applied)
  const analytics = useAnalytics()
  const [adding, setAdding] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const searchRef = useRef<HTMLInputElement>(null)
  // The cards always describe the whole inventory, never the filtered rows.
  const summary = inventory ? summarizeDevices(inventory) : null
  const dismissNotice = useCallback(() => setNotice(null), [])

  function clearFilters() {
    setFilters(NO_FILTERS)
    searchRef.current?.focus() // the Clear Filters button is disabled once it has run
  }

  function handleAdded(device: Device) {
    setAdding(false)
    setNotice(`Added ${device.name} (${device.device_id}).`)
    reload() // refreshes the inventory table and the summary cards
    analytics.reload() // and the analytics, which count the new device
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
        <button type="button" className="button button--primary" onClick={() => setAdding(true)}>
          <span aria-hidden="true">+</span> Add Device
        </button>
      </header>

      {/* The live region stays mounted so a new message is announced when it appears. */}
      <div role="status">{notice && <Notice message={notice} onDismiss={dismissNotice} />}</div>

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
              No devices have been registered yet. Use Add Device to register one.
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

          {devices && devices.length > 0 && <DeviceTable devices={devices} />}
        </section>
      </main>

      {adding && <AddDeviceDialog onClose={() => setAdding(false)} onAdded={handleAdded} />}
    </div>
  )
}
