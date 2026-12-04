import type { Ref } from 'react'
import { capitalize } from '../format'
import { DEVICE_STATUSES, DEVICE_TYPES, type DeviceFilters } from '../types'

interface FilterBarProps {
  filters: DeviceFilters
  canClear: boolean
  searchRef: Ref<HTMLInputElement>
  onChange: (filters: DeviceFilters) => void
  onClear: () => void
}

// The search box and the Status and Device Type selects. The values are only reported;
// the backend does the filtering.
export function FilterBar({ filters, canClear, searchRef, onChange, onClear }: FilterBarProps) {
  return (
    <form
      className="filters"
      role="search"
      aria-label="Filter devices"
      onSubmit={(event) => event.preventDefault()}
    >
      <div className="field filters__search">
        <label htmlFor="filter-search">Search</label>
        <input
          id="filter-search"
          ref={searchRef}
          type="search"
          autoComplete="off"
          spellCheck={false}
          maxLength={100}
          placeholder="Search by name, ID or IP"
          value={filters.search}
          onChange={(event) => onChange({ ...filters, search: event.target.value })}
        />
      </div>

      <div className="field">
        <label htmlFor="filter-status">Status</label>
        <select
          id="filter-status"
          value={filters.status}
          onChange={(event) =>
            onChange({
              ...filters,
              status: DEVICE_STATUSES.find((value) => value === event.target.value) ?? '',
            })
          }
        >
          <option value="">All</option>
          {DEVICE_STATUSES.map((value) => (
            <option key={value} value={value}>
              {capitalize(value)}
            </option>
          ))}
        </select>
      </div>

      <div className="field">
        <label htmlFor="filter-type">Device Type</label>
        <select
          id="filter-type"
          value={filters.deviceType}
          onChange={(event) =>
            onChange({
              ...filters,
              deviceType: DEVICE_TYPES.find((value) => value === event.target.value) ?? '',
            })
          }
        >
          <option value="">All</option>
          {DEVICE_TYPES.map((value) => (
            <option key={value} value={value}>
              {capitalize(value)}
            </option>
          ))}
        </select>
      </div>

      <button type="button" className="button button--secondary filters__clear" disabled={!canClear} onClick={onClear}>
        Clear Filters
      </button>
    </form>
  )
}
