import { useCallback, useEffect, useState } from 'react'
import { fetchDeviceAnalytics } from '../api'
import { describeError, isAbortError } from '../errors'
import type { DeviceAnalytics } from '../types'

// The result of one load; `key` says which load it answers, so "loading" is simply
// "the current load has no outcome yet" and no state is set inside the effect.
interface Outcome {
  key: number
  analytics: DeviceAnalytics | null
  error: string | null
}

// Loads GET /analytics/devices on mount. reload() loads it again while the previous
// numbers stay on screen, e.g. after a device has been registered.
export function useAnalytics() {
  const [version, setVersion] = useState(0)
  const [outcome, setOutcome] = useState<Outcome | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    fetchDeviceAnalytics(controller.signal)
      .then((analytics) => {
        if (!controller.signal.aborted) setOutcome({ key: version, analytics, error: null })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted && !isAbortError(error)) {
          setOutcome({ key: version, analytics: null, error: describeError(error) })
        }
      })
    return () => controller.abort()
  }, [version])

  const reload = useCallback(() => setVersion((count) => count + 1), [])
  const loading = outcome === null || outcome.key !== version

  return {
    analytics: outcome?.analytics ?? null,
    error: loading ? null : (outcome?.error ?? null),
    loading,
    reload,
  }
}
