import { LuServer, LuWifi, LuWifiOff } from 'react-icons/lu'
import type { DeviceSummary } from '../types'

// Each card has its own tint; the class names are written out so Tailwind can find them.
const CARDS = [
  {
    key: 'total',
    label: 'Total Devices',
    Icon: LuServer,
    card: 'from-indigo-500/25 via-sky-500/10 to-white/[0.02] hover:border-cyan-300/40',
    icon: 'text-cyan-200',
  },
  {
    key: 'online',
    label: 'Online Devices',
    Icon: LuWifi,
    card: 'from-emerald-500/25 via-teal-500/10 to-white/[0.02] hover:border-emerald-300/40',
    icon: 'text-emerald-200',
  },
  {
    key: 'offline',
    label: 'Offline Devices',
    Icon: LuWifiOff,
    card: 'from-rose-500/25 via-orange-500/10 to-white/[0.02] hover:border-rose-300/40',
    icon: 'text-rose-200',
  },
] as const

interface SummaryCardsProps {
  summary: DeviceSummary | null // null until the devices have loaded
}

export function SummaryCards({ summary }: SummaryCardsProps) {
  return (
    <section aria-label="Device summary">
      <dl className="grid gap-4 sm:grid-cols-3">
        {CARDS.map(({ key, label, Icon, card, icon }, index) => (
          <div
            key={key}
            className={`relative animate-fade-up overflow-hidden rounded-2xl border border-white/10 bg-linear-to-br p-5 shadow-xl shadow-black/30 transition duration-300 hover:-translate-y-1 ${card}`}
            style={{ animationDelay: `${index * 90}ms` }}
          >
            <dt className="text-sm font-medium text-slate-300">{label}</dt>
            <dd className="mt-3 text-4xl font-bold tabular-nums text-white">
              {summary ? (
                summary[key]
              ) : (
                <>
                  <span aria-hidden="true" className="block h-10 w-16 animate-pulse rounded-lg bg-white/10" />
                  <span className="sr-only">Not available yet</span>
                </>
              )}
            </dd>
            <span
              aria-hidden="true"
              className={`absolute right-4 top-4 grid size-11 place-items-center rounded-xl bg-white/10 ring-1 ring-white/10 ${icon}`}
            >
              <Icon className="size-5" />
            </span>
          </div>
        ))}
      </dl>
    </section>
  )
}
