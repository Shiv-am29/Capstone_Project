import './App.css'
import { DeviceTable } from './components/DeviceTable'
import { SummaryCards } from './components/SummaryCards'
import { useDevices } from './hooks/useDevices'
import { summarizeDevices } from './summary'

export default function App() {
  const { state, retry } = useDevices()
  const devices = state.status === 'success' ? state.devices : null
  const summary = devices ? summarizeDevices(devices) : null

  return (
    <div className="page">
      <header className="brand">
        <div className="brand__logo" aria-hidden="true">
          NP
        </div>
        <div>
          <h1>NetPulse</h1>
          <p className="brand__tagline">Network Monitoring Dashboard</p>
        </div>
      </header>

      <main>
        <SummaryCards summary={summary} />

        <section className="panel" aria-labelledby="inventory-title" aria-busy={state.status === 'loading'}>
          <div className="panel__header">
            <div>
              <p className="panel__eyebrow">Overview</p>
              <h2 id="inventory-title">Device Inventory</h2>
            </div>
            {devices && (
              <span className="pill">
                {devices.length} {devices.length === 1 ? 'device' : 'devices'}
              </span>
            )}
          </div>

          {state.status === 'loading' && (
            <p className="panel__message" role="status">
              Loading devices…
            </p>
          )}

          {state.status === 'error' && (
            <div className="panel__message panel__message--error" role="alert">
              <p>{state.message}</p>
              <button type="button" className="button" onClick={retry}>
                Try again
              </button>
            </div>
          )}

          {devices && devices.length === 0 && (
            <p className="panel__message" role="status">
              No devices have been registered yet.
            </p>
          )}

          {devices && devices.length > 0 && <DeviceTable devices={devices} />}
        </section>
      </main>
    </div>
  )
}
