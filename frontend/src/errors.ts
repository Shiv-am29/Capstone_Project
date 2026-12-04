import { ApiError } from './api'

// A user-facing message for a failed API call.
export function describeError(error: unknown): string {
  // A network failure, or the Vite proxy answering 5xx when FastAPI is down.
  if (error instanceof TypeError || (error instanceof ApiError && error.status >= 500)) {
    return 'Could not reach the NetPulse API. Make sure the FastAPI server is running, then try again.'
  }
  if (error instanceof ApiError) {
    return `The NetPulse API responded with HTTP ${error.status}.`
  }
  return 'The NetPulse API returned data the dashboard cannot read.'
}
