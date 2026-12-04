import { useEffect, useState } from 'react'

// Follows `value` after it has stopped changing for `delayMs`. An empty value is
// applied at once, so clearing a field never waits.
export function useDebouncedValue(value: string, delayMs: number): string {
  const [debounced, setDebounced] = useState(value)

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), value === '' ? 0 : delayMs)
    return () => clearTimeout(timer)
  }, [value, delayMs])

  return debounced
}
