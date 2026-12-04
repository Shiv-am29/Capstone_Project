import { readApiError } from '../api'
import { apiRequest } from '../apiClient'
import { USER_ROLES, type Credentials, type LoginToken, type UserProfile } from './types'

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isLoginToken(value: unknown): value is LoginToken {
  return (
    isRecord(value) &&
    typeof value.access_token === 'string' &&
    value.access_token.length > 0 &&
    value.token_type === 'bearer' &&
    typeof value.expires_in === 'number' &&
    Number.isInteger(value.expires_in) &&
    value.expires_in > 0
  )
}

function isUserProfile(value: unknown): value is UserProfile {
  return (
    isRecord(value) &&
    typeof value.id === 'number' &&
    typeof value.username === 'string' &&
    typeof value.role === 'string' &&
    USER_ROLES.some((role) => role === value.role) &&
    typeof value.is_active === 'boolean' &&
    typeof value.created_at === 'string'
  )
}

// POST /auth/login answers 200 with a bearer token, 401 for a wrong username or password
// (one answer for every failure) and 422 for a malformed body.
export async function requestToken(
  credentials: Credentials,
  signal?: AbortSignal,
): Promise<LoginToken> {
  const response = await apiRequest('/auth/login', {
    method: 'POST',
    anonymous: true,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(credentials),
    signal,
  })
  if (!response.ok) {
    throw await readApiError(response, `POST /auth/login failed with HTTP ${response.status}`)
  }
  const data: unknown = await response.json()
  if (!isLoginToken(data)) throw new Error('POST /auth/login returned an unexpected payload')
  return data
}

// GET /auth/me: who the access token belongs to, with the role the database holds now.
export async function fetchProfile(signal?: AbortSignal): Promise<UserProfile> {
  const response = await apiRequest('/auth/me', { signal })
  if (!response.ok) {
    throw await readApiError(response, `GET /auth/me failed with HTTP ${response.status}`)
  }
  const data: unknown = await response.json()
  if (!isUserProfile(data)) throw new Error('GET /auth/me returned an unexpected payload')
  return data
}
