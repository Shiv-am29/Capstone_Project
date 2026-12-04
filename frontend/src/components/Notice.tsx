import { useEffect } from 'react'

const AUTO_DISMISS_MS = 8000

interface NoticeProps {
  message: string
  onDismiss: () => void
}

export function Notice({ message, onDismiss }: NoticeProps) {
  useEffect(() => {
    const timer = setTimeout(onDismiss, AUTO_DISMISS_MS)
    return () => clearTimeout(timer)
  }, [message, onDismiss])

  return (
    <div className="notice">
      <p>{message}</p>
      <button type="button" className="icon-button" aria-label="Dismiss notification" onClick={onDismiss}>
        <span aria-hidden="true">×</span>
      </button>
    </div>
  )
}
