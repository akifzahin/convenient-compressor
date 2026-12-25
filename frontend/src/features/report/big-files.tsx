import { useMemo } from "react"
import { FileVideo, Image as ImageIcon } from "lucide-react"
import { FileActions } from "@/features/report/file-actions"
import { ReportCard } from "@/features/report/report-card"
import type { Item } from "@/shared/lib/api"
import { baseName, dirName, fmt } from "@/shared/lib/format"

// The six biggest files, each with a bar that grows in. These are the ones worth shrinking first.
export function BigFiles({ items, onPick }: { items: Item[]; onPick: (list: Item[], title: string) => void }) {
  const top = useMemo(() => [...items].sort((a, b) => b.size - a.size).slice(0, 6), [items])
  if (top.length < 2) return null
  const max = top[0].size || 1
  return (
    <ReportCard title="Biggest files">
      <ul className="space-y-3.5">
        {top.map((f, i) => {
          const Icon = f.kind === "video" ? FileVideo : ImageIcon
          return (
            <li key={f.id} className="flex items-center gap-3" title={f.path}>
              <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 text-sm">
                <Icon className="size-4 shrink-0 text-data" />
                <span className="min-w-0 flex-1 truncate font-medium">{f.name}</span>
                <span className="font-semibold tabular-nums">{fmt(f.size)}</span>
              </div>
              <div className="mt-1.5 h-2 rounded-full bg-muted">
                <div
                  className="grow-x h-full rounded-full bg-data"
                  style={{ width: `${Math.max(3, (f.size / max) * 100)}%`, animationDelay: `${150 + i * 80}ms` }}
                />
              </div>
              <div className="mt-1 truncate text-xs text-muted-foreground">{baseName(dirName(f.path))}</div>
              </div>
              <FileActions file={f} onPick={onPick} />
            </li>
          )
        })}
      </ul>
    </ReportCard>
  )
}
