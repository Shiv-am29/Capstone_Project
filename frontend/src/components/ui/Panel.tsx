import type { ComponentProps } from 'react'
import { PANEL_CLASSES } from './styles'

interface PanelProps extends ComponentProps<'section'> {
  // Position in the page's entrance sequence: later panels fade in a little after earlier ones.
  order?: number
}

export function Panel({ order = 0, className = '', style, children, ...rest }: PanelProps) {
  return (
    <section
      {...rest}
      className={`${PANEL_CLASSES} animate-fade-up ${className}`}
      style={{ animationDelay: `${order * 90}ms`, ...style }}
    >
      {children}
    </section>
  )
}
