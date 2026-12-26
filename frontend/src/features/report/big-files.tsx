import { useMemo, useState } from "react"
import { FileVideo, Image as ImageIcon } from "lucide-react"
import { FileActions } from "@/features/report/file-actions"
import { ReportCard } from "@/features/report/report-card"
import type { Verdict } from "@/features/report/use-savings"
import type { Item } from "@/shared/lib/api"
import { baseName, dirName, fmt } from "@/shared/lib/format"

// Six files with a bar that grows in: the ones that would free the most space, or simply the biggest.
export function BigFiles({
  items,
  savings,
  onPick,
}: {
  items: Item[]
  savings: Record<number, [number, Verdict]> | null
  onPick: (list: Item[], title: string) => void
}) {
  const [mode, setMode] = useState<"save" | "size">("save")
  const bySaving = mode === "save" && savings !== null
  const value = (f: Item) => (bySaving ? (savings[f.id]?.[0] ?? 0) : f.size)
  const top = useMemo(() => {
    const v = (f: Item) => (mode === "save" && savings ? (savings[f.id]?.[0] ?? 0) : f.size)
    return [...items].sort((a, b) => v(b) - v(a)).filter((f) => v(f) > 0).slice(0, 6)
  }, [items, savings, mode])
  if (items.length < 2) return null
  const max = (top[0] && value(top[0])) || 1
  return (
    <ReportCard title={mode === "save" ? "Best savings first" : "Biggest files"}>
      <div className="mb-4 inline-flex rounded-lg border p-0.5">
        {(
          [
            ["save", "Best savings"],
            ["size", "Biggest"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            aria-pressed={mode === id}
            onClick={() => setMode(id)}
            className={"rounded-md px-3 py-1 text-sm " + (mode === id ? "bg-primary text-primary-foreground" : "text-muted-foreground")}
          >
            {label}
          </button>
        ))}
      </div>
      {mode === "save" && !savings && <p className="mb-3 text-sm text-muted-foreground">Still looking; showing the biggest for now.</p>}
      {top.length === 0 && <p className="text-sm text-muted-foreground">Nothing here would shrink much.</p>}
      <ul className="space-y-3.5">
        {top.map((f, i) => {
          const Icon = f.kind === "video" ? FileVideo : ImageIcon
          return (
            <li key={f.id} className="flex items-center gap-3" title={f.path}>
              <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 text-sm">
                <Icon className="size-4 shrink-0 text-data" />
                <span className="min-w-0 flex-1 truncate font-medium">{f.name}</span>
                <span className="font-semibold tabular-nums">{bySaving ? "saves ~" + fmt(value(f)) : fmt(f.size)}</span>
              </div>
              <div className="mt-1.5 h-2 rounded-full bg-muted">
                <div
                  className="grow-x h-full rounded-full bg-data"
                  style={{ width: `${Math.max(3, (value(f) / max) * 100)}%`, animationDelay: `${150 + i * 80}ms` }}
                />
              </div>
              <div className="mt-1 truncate text-xs text-muted-foreground">
                {baseName(dirName(f.path))}
                {bySaving ? `, ${fmt(f.size)} now` : ""}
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
