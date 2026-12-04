import type { ReactNode } from 'react'

interface StateMessageProps {
  icon: ReactNode
  tone?: 'neutral' | 'error'
  role?: 'status' | 'alert'
  children: ReactNode
}

// Loading, empty and error states inside a panel: an icon, then the message (and an action).
export function StateMessage({ icon, tone = 'neutral', role, children }: StateMessageProps) {
  const colours =
    tone === 'error'
      ? 'border-rose-400/30 bg-rose-500/[0.06] text-rose-100'
      : 'border-white/15 bg-white/[0.03] text-slate-300'
  return (
    <div
      role={role}
      className={`flex animate-fade-in flex-col items-center gap-3 rounded-2xl border border-dashed px-6 py-10 text-center ${colours}`}
    >
      <span className="grid size-12 place-items-center rounded-2xl bg-white/10 ring-1 ring-white/10">{icon}</span>
      {children}
    </div>
  )
}
