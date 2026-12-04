// Class names shared by several components, so the look is defined in one place.
// Tailwind finds them here because it scans every source file.

type ButtonVariant = 'primary' | 'secondary' | 'ghost'
type ButtonSize = 'md' | 'sm'

const BUTTON_BASE =
  'inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-xl font-semibold transition-all duration-200 ease-out active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50'

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  // Dark text on a bright gradient: at least 10:1 contrast along the whole gradient.
  primary:
    'bg-linear-to-r from-cyan-300 via-sky-300 to-indigo-300 text-ink-950 shadow-lg shadow-cyan-500/25 hover:-translate-y-0.5 hover:shadow-xl hover:shadow-cyan-400/40 hover:brightness-110',
  secondary: 'border border-white/15 bg-white/[0.06] text-slate-100 hover:border-white/30 hover:bg-white/[0.12]',
  ghost: 'text-slate-300 hover:bg-white/10 hover:text-white',
}

const BUTTON_SIZES: Record<ButtonSize, string> = {
  md: 'px-4 py-2.5 text-sm',
  sm: 'px-3 py-1.5 text-xs',
}

export function buttonClasses(variant: ButtonVariant = 'secondary', size: ButtonSize = 'md'): string {
  return `${BUTTON_BASE} ${BUTTON_VARIANTS[variant]} ${BUTTON_SIZES[size]}`
}

// A glass panel: a faint gradient over the dark background, with a hairline border.
export const PANEL_CLASSES =
  'rounded-2xl border border-white/10 bg-linear-to-b from-white/[0.07] to-white/[0.02] p-5 shadow-xl shadow-black/30 sm:p-6'

export const LABEL_CLASSES = 'text-sm font-medium text-slate-200'

// Inputs and selects. The red border follows aria-invalid, so it can never disagree with
// what a screen reader announces.
export const FIELD_CLASSES =
  'w-full rounded-xl border border-white/10 bg-white/[0.05] px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-300/70 transition duration-200 hover:border-white/25 focus:border-cyan-300/70 focus:bg-white/[0.08] aria-[invalid=true]:border-rose-400/70 disabled:opacity-60 read-only:opacity-80 [&>option]:bg-ink-900 [&>option]:text-slate-100'
