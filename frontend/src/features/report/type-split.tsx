import { tint } from "@/features/report/report-card"
import type { Row } from "@/features/report/rows"

// One wide bar split into photos and videos, with the numbers underneath.
export function TypeSplit({ rows }: { rows: Row[] }) {
  if (rows.length === 0) return null
  const shades = [100, 48]
  const ordered = [...rows].sort((a, b) => b.bytes - a.bytes)
  return (
    <div role="img" aria-label={ordered.map((r) => `${r.name} ${r.label} in ${r.count} files`).join(", ")}>
      <div className="flex h-4 gap-0.5 overflow-hidden rounded-full">
        {ordered.map((r, i) => (
          <div
            key={r.name}
            className="grow-x h-full"
            style={{ flexGrow: r.bytes, background: tint(shades[i] ?? 30), animationDelay: `${i * 120}ms` }}
          />
        ))}
      </div>
      <div className="mt-3 flex flex-wrap gap-x-8 gap-y-2 text-sm">
        {ordered.map((r, i) => (
          <div key={r.name} className="flex items-center gap-2">
            <span className="size-3 rounded-[4px]" style={{ background: tint(shades[i] ?? 30) }} />
            <span className="font-semibold">{r.name}</span>
            <span className="text-muted-foreground">
              {r.label}, {r.count} file{r.count === 1 ? "" : "s"}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}
