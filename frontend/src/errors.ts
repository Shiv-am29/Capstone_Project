import { ApiError } from './api'

const UNREACHABLE =
  'Could not reach the NetPulse API. Make sure the FastAPI server is running, then try again.'

// A request cancelled on purpose (the user signed out, or the view went away) is not a failure.
export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

function isUnreachable(error: unknown): boolean {
  // A network failure, or the Vite proxy answering 5xx when FastAPI is down.
  return error instanceof TypeError || (error instanceof ApiError && error.status >= 500)
}

// A user-facing message for a failed API call. It never repeats what the server sent.
export function describeError(error: unknown): string {
  if (isUnreachable(error)) return UNREACHABLE
  if (error instanceof ApiError && error.status === 401) {
    return 'Your session has ended. Please sign in again.'
  }
  if (error instanceof ApiError && error.status === 403) {
    return 'You do not have permission to do that.'
  }
  if (error instanceof ApiError) {
    return `The NetPulse API responded with HTTP ${error.status}.`
  }
  return 'The NetPulse API returned data the dashboard cannot read.'
}

// The message under the sign-in form. A wrong username, a wrong password and a disabled
// account all give the same text, exactly like the API.
export function describeLoginError(error: unknown): string {
  if (isUnreachable(error)) return UNREACHABLE
  if (error instanceof ApiError && error.status === 401) return 'Invalid username or password.'
  if (error instanceof ApiError && error.status === 422) return 'Enter your username and password.'
  return 'Sign-in failed. Please try again.'
}

// The message after trying to change a device's status.
export function describeStatusError(error: unknown): string {
  if (isUnreachable(error)) return UNREACHABLE
  if (error instanceof ApiError && error.status === 403) {
    return 'You do not have permission to change a device status.'
  }
  if (error instanceof ApiError && error.status === 404) {
    return 'That device no longer exists. The list has been refreshed.'
  }
  return 'The device status could not be changed. Please try again.'
}
