import type { DeviceSummary } from '../types'

const CARDS = [
  { key: 'total', label: 'Total Devices' },
  { key: 'online', label: 'Online Devices' },
  { key: 'offline', label: 'Offline Devices' },
] as const

interface SummaryCardsProps {
  summary: DeviceSummary | null // null until the devices have loaded
}

export function SummaryCards({ summary }: SummaryCardsProps) {
  return (
    <section aria-label="Device summary">
      <dl className="summary">
        {CARDS.map(({ key, label }) => (
          <div className={`card card--${key}`} key={key}>
            <dt className="card__label">{label}</dt>
            <dd className="card__value">
              {summary ? (
                summary[key]
              ) : (
                <>
                  <span aria-hidden="true">–</span>
                  <span className="visually-hidden">Not available yet</span>
                </>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
