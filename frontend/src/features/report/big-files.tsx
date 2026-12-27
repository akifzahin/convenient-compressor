import { useMemo } from "react"
import { FileName } from "@/shared/components/file-name"
import { FileVideo, Image as ImageIcon } from "lucide-react"
import { FileActions } from "@/features/report/file-actions"
import { ReportCard } from "@/features/report/report-card"
import type { Verdict } from "@/features/report/use-savings"
import type { Item } from "@/shared/lib/api"
import { baseName, dirName, fmt } from "@/shared/lib/format"

// The six files that would free the most space, with a bar that grows in.
export function BigFiles({
  items,
  savings,
  onPick,
}: {
  items: Item[]
  savings: Record<number, [number, Verdict]> | null
  onPick: (list: Item[], title: string) => void
}) {
  const value = (f: Item) => savings?.[f.id]?.[0] ?? 0
  const top = useMemo(() => {
    const v = (f: Item) => savings?.[f.id]?.[0] ?? 0
    return [...items].sort((a, b) => v(b) - v(a)).filter((f) => v(f) > 0).slice(0, 6)
  }, [items, savings])
  if (items.length < 2) return null
  const max = (top[0] && value(top[0])) || 1
  return (
    <ReportCard title="Biggest savings">
      {!savings && <p className="text-sm text-muted-foreground">Still looking at your files...</p>}
      {savings && top.length === 0 && <p className="text-sm text-muted-foreground">Nothing here would shrink much.</p>}
      <ul className="space-y-3.5">
        {top.map((f, i) => {
          const Icon = f.kind === "video" ? FileVideo : ImageIcon
          return (
            <li key={f.id} className="flex items-center gap-3" title={f.path}>
              <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 text-sm">
                <Icon className="size-4 shrink-0 text-data" />
                <span className="flex min-w-0 flex-1 font-medium">
                  <FileName id={f.id} name={f.name} />
                </span>
                <span className="font-semibold tabular-nums">
                  {fmt(f.size)} → about {fmt(f.size - value(f))}
                </span>
              </div>
              <div className="mt-1.5 h-2 rounded-full bg-muted">
                <div
                  className="grow-x h-full rounded-full bg-data"
                  style={{ width: `${Math.max(3, (value(f) / max) * 100)}%`, animationDelay: `${150 + i * 80}ms` }}
                />
              </div>
              <div className="mt-1 truncate text-xs text-muted-foreground">
                {baseName(dirName(f.path))}
              </div>
              </div>
              <FileActions file={f} onPick={onPick} />
            </li>
          )
        })}
      </ul>
    </ReportCard>
  )
}
