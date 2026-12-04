import { useEffect } from 'react'

const AUTO_DISMISS_MS = 8000

export type NoticeTone = 'success' | 'error'

interface NoticeProps {
  message: string
  tone?: NoticeTone
  onDismiss: () => void
}

export function Notice({ message, tone = 'success', onDismiss }: NoticeProps) {
  useEffect(() => {
    const timer = setTimeout(onDismiss, AUTO_DISMISS_MS)
    return () => clearTimeout(timer)
  }, [message, onDismiss])

  return (
    <div className={`notice notice--${tone}`} role={tone === 'error' ? 'alert' : undefined}>
      <p>{message}</p>
      <button type="button" className="icon-button" aria-label="Dismiss notification" onClick={onDismiss}>
        <span aria-hidden="true">×</span>
      </button>
    </div>
  )
}
