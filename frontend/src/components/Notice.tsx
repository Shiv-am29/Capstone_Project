import { useEffect } from 'react'
import { LuCircleAlert, LuCircleCheck, LuX } from 'react-icons/lu'

const AUTO_DISMISS_MS = 8000

export type NoticeTone = 'success' | 'error'

const TONES: Record<NoticeTone, string> = {
  success: 'border-emerald-300/30 bg-emerald-400/10 text-emerald-50',
  error: 'border-rose-400/35 bg-rose-500/10 text-rose-50',
}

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
    <div
      className={`mt-4 flex animate-slide-down items-start gap-3 rounded-2xl border px-4 py-3 shadow-lg shadow-black/20 ${TONES[tone]}`}
      role={tone === 'error' ? 'alert' : undefined}
    >
      {tone === 'error' ? (
        <LuCircleAlert className="mt-0.5 size-5 shrink-0 text-rose-300" />
      ) : (
        <LuCircleCheck className="mt-0.5 size-5 shrink-0 text-emerald-300" />
      )}
      <p className="min-w-0 flex-1 break-words text-sm">{message}</p>
      <button
        type="button"
        className="grid size-7 shrink-0 place-items-center rounded-lg text-slate-300 transition duration-200 hover:bg-white/10 hover:text-white"
        aria-label="Dismiss notification"
        onClick={onDismiss}
      >
        <LuX className="size-4" />
      </button>
    </div>
  )
}
