import type { ReactNode } from 'react'

interface PanelHeaderProps {
  eyebrow: string
  title: string
  titleId?: string
  icon: ReactNode
  children?: ReactNode // anything to show at the right-hand end, such as a count
}

export function PanelHeader({ eyebrow, title, titleId, icon, children }: PanelHeaderProps) {
  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-linear-to-br from-cyan-400/20 to-indigo-400/20 text-cyan-200 ring-1 ring-white/10">
          {icon}
        </span>
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-cyan-300">{eyebrow}</p>
          <h2 id={titleId} className="text-lg font-semibold text-white">
            {title}
          </h2>
        </div>
      </div>
      {children}
    </div>
  )
}
