import { useCallback, useEffect, useState } from 'react'
import { ApiError, fetchDevices } from '../api'
import { NO_FILTERS, hasActiveFilters } from '../filters'
import type { Device, DeviceFilters } from '../types'

// The result of one load. `key` says which request it answers, so a load in progress
// is simply "the current request has no outcome yet" and no state is set in the effect.
interface Outcome {
  key: string
  devices: Device[] | null
  error: string | null
}

function describeError(error: unknown): string {
  // A network failure, or the Vite proxy answering 5xx when FastAPI is down.
  if (error instanceof TypeError || (error instanceof ApiError && error.status >= 500)) {
    return 'Could not reach the NetPulse API. Make sure the FastAPI server is running, then try again.'
  }
  if (error instanceof ApiError) {
    return `The NetPulse API responded with HTTP ${error.status}.`
  }
  return 'The NetPulse API returned data the dashboard cannot read.'
}

function requestKey(version: number, filters: DeviceFilters): string {
  return `${version}|${filters.search}|${filters.status}|${filters.deviceType}`
}

// Loads from GET /devices:
//  - `inventory`: every device, for the summary cards (and the table while unfiltered);
//  - `devices`: the rows to show, filtered by the backend while a search or filter is
//    active. Rows already on screen stay until the new ones arrive (`loading`).
// reload() fetches everything again, e.g. after registering a device.
export function useDevices(filters: DeviceFilters) {
  const [version, setVersion] = useState(0)
  const [inventory, setInventory] = useState<Outcome | null>(null)
  const [matches, setMatches] = useState<Outcome | null>(null)
  const [lastShown, setLastShown] = useState<Device[] | null>(null)

  const { search, status, deviceType } = filters
  const filtered = hasActiveFilters(filters)
  const inventoryKey = requestKey(version, NO_FILTERS)
  const matchesKey = requestKey(version, filters)

  useEffect(() => {
    const controller = new AbortController()
    fetchDevices(NO_FILTERS, controller.signal)
      .then((devices) => {
        if (!controller.signal.aborted) setInventory({ key: inventoryKey, devices, error: null })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setInventory({ key: inventoryKey, devices: null, error: describeError(error) })
        }
      })
    return () => controller.abort()
  }, [inventoryKey])

  useEffect(() => {
    if (!filtered) return
    const controller = new AbortController()
    fetchDevices({ search, status, deviceType }, controller.signal)
      .then((devices) => {
        if (!controller.signal.aborted) setMatches({ key: matchesKey, devices, error: null })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setMatches({ key: matchesKey, devices: null, error: describeError(error) })
        }
      })
    return () => controller.abort()
  }, [filtered, search, status, deviceType, matchesKey])

  const reload = useCallback(() => setVersion((count) => count + 1), [])

  // The outcome for the current request, once it has finished.
  const current = filtered
    ? matches?.key === matchesKey
      ? matches
      : null
    : inventory?.key === inventoryKey
      ? inventory
      : null
  // Remember the rows last shown so they stay on screen while the next request runs.
  if (current?.devices && current.devices !== lastShown) setLastShown(current.devices)

  return {
    inventory: inventory?.devices ?? null,
    devices: current ? current.devices : lastShown,
    error: current?.error ?? null,
    loading: current === null,
    reload,
  }
}
