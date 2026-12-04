export function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

// "21 devices", or "3 of 21 devices" while a search or filter is applied.
export function deviceCount(shown: number, total: number | null, filtered: boolean): string {
  const showTotal = filtered && total !== null
  const noun = (showTotal ? total : shown) === 1 ? 'device' : 'devices'
  return showTotal ? `${shown} of ${total} ${noun}` : `${shown} ${noun}`
}

// The browser's own date and time format, for example "12/4/2026, 4:32:30 AM".
export function formatTimestamp(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString()
}

// The share of `part` in `whole` as a percentage; 0 when `whole` is 0.
export function percentOf(part: number, whole: number): number {
  return whole === 0 ? 0 : (part / whole) * 100
}
