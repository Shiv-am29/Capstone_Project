import type { Ref } from 'react'
import { LuChevronDown, LuRotateCcw, LuSearch } from 'react-icons/lu'
import { capitalize } from '../format'
import { DEVICE_STATUSES, DEVICE_TYPES, type DeviceFilters } from '../types'
import { FIELD_CLASSES, LABEL_CLASSES, buttonClasses } from './ui/styles'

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
      className="mb-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-[minmax(0,1fr)_12rem_12rem_auto] lg:items-end"
      role="search"
      aria-label="Filter devices"
      onSubmit={(event) => event.preventDefault()}
    >
      <div className="space-y-1.5 sm:col-span-2 lg:col-span-1">
        <label htmlFor="filter-search" className={LABEL_CLASSES}>
          Search
        </label>
        <div className="relative">
          <LuSearch className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
          <input
            id="filter-search"
            ref={searchRef}
            type="search"
            autoComplete="off"
            spellCheck={false}
            maxLength={100}
            placeholder="Search by name, ID or IP"
            value={filters.search}
            className={`${FIELD_CLASSES} pl-10 [&::-webkit-search-cancel-button]:hidden`}
            onChange={(event) => onChange({ ...filters, search: event.target.value })}
          />
        </div>
      </div>

      <div className="space-y-1.5">
        <label htmlFor="filter-status" className={LABEL_CLASSES}>
          Status
        </label>
        <div className="relative">
          <select
            id="filter-status"
            value={filters.status}
            className={`${FIELD_CLASSES} appearance-none pr-10`}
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
          <LuChevronDown className="pointer-events-none absolute right-3.5 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
        </div>
      </div>

      <div className="space-y-1.5">
        <label htmlFor="filter-type" className={LABEL_CLASSES}>
          Device Type
        </label>
        <div className="relative">
          <select
            id="filter-type"
            value={filters.deviceType}
            className={`${FIELD_CLASSES} appearance-none pr-10`}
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
          <LuChevronDown className="pointer-events-none absolute right-3.5 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
        </div>
      </div>

      <button
        type="button"
        className={`${buttonClasses('secondary')} sm:col-span-2 lg:col-span-1`}
        disabled={!canClear}
        onClick={onClear}
      >
        <LuRotateCcw className="size-4" />
        Clear Filters
      </button>
    </form>
  )
}
