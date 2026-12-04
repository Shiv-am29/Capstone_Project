export function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

// "21 devices", or "3 of 21 devices" while a search or filter is applied.
export function deviceCount(shown: number, total: number | null, filtered: boolean): string {
  const showTotal = filtered && total !== null
  const noun = (showTotal ? total : shown) === 1 ? 'device' : 'devices'
  return showTotal ? `${shown} of ${total} ${noun}` : `${shown} ${noun}`
}
