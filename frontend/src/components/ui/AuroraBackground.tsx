// The page background: a deep navy gradient with three slowly drifting glows and a faint
// grid. It is decorative (hidden from assistive technology), never receives clicks, and
// is clipped to the viewport so it cannot cause sideways scrolling.
export function AuroraBackground() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 -z-10 overflow-hidden bg-linear-to-br from-ink-950 via-[#0b1030] to-[#150a2e]"
    >
      <div className="absolute -left-32 -top-40 size-[34rem] animate-drift-a rounded-full bg-indigo-600/30 blur-3xl will-change-transform" />
      <div className="absolute -right-40 top-1/3 size-[38rem] animate-drift-b rounded-full bg-cyan-500/20 blur-3xl will-change-transform" />
      <div className="absolute -bottom-48 left-1/4 size-[36rem] animate-drift-c rounded-full bg-fuchsia-600/20 blur-3xl will-change-transform" />
      <div className="absolute inset-0 bg-[linear-gradient(rgb(255_255_255/0.035)_1px,transparent_1px),linear-gradient(90deg,rgb(255_255_255/0.035)_1px,transparent_1px)] bg-[size:56px_56px] [mask-image:radial-gradient(ellipse_at_center,black,transparent_78%)]" />
    </div>
  )
}
