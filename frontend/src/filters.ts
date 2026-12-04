import type { DeviceFilters } from './types'

export const NO_FILTERS: DeviceFilters = { search: '', status: '', deviceType: '' }

export function hasActiveFilters(filters: DeviceFilters): boolean {
  return filters.search.trim() !== '' || filters.status !== '' || filters.deviceType !== ''
}
