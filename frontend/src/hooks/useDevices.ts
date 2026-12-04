import { useCallback, useEffect, useState } from 'react'
import { ApiError, fetchDevices } from '../api'
import type { Device } from '../types'

export type DevicesState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'success'; devices: Device[] }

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

// Loads GET /devices once on mount; retry() loads it again.
export function useDevices() {
  const [state, setState] = useState<DevicesState>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    fetchDevices(controller.signal)
      .then((devices) => {
        if (!controller.signal.aborted) setState({ status: 'success', devices })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setState({ status: 'error', message: describeError(error) })
        }
      })
    return () => controller.abort()
  }, [attempt])

  const retry = useCallback(() => {
    setState({ status: 'loading' })
    setAttempt((count) => count + 1)
  }, [])

  return { state, retry }
}
