import type { ReactNode } from "react"

export function ReportCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-2xl border bg-card p-5">
      <h3 className="display mb-4 text-lg font-bold">{title}</h3>
      {children}
    </section>
  )
}

// A green shade for charts that works in light and dark mode. 100 = full green, lower = paler.
export const tint = (percent: number) => `color-mix(in srgb, var(--data) ${percent}%, var(--card))`
