import { ReportCard, tint } from "@/features/report/report-card"
import type { Verdict } from "@/features/report/use-savings"
import { Button } from "@/shared/ui/button"
import { Progress } from "@/shared/ui/progress"
import type { Item } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"

const PARTS: { id: Verdict; title: string; color: string }[] = [
  { id: "done", title: "Already compressed", color: tint(100) },
  { id: "worth", title: "Worth compressing", color: tint(55) },
  { id: "efficient", title: "Leave alone", color: "var(--muted-foreground)" },
]

// The whole library in three parts, so it is clear how much is left to do.
export function WorthChart({
  items,
  savings,
  progress,
  percent,
  onPick,
}: {
  items: Item[]
  savings: Record<number, [number, Verdict]> | null
  progress: string
  percent: number | null
  onPick: (list: Item[], title: string) => void
}) {
  if (!savings)
    return (
      <ReportCard title="What's worth compressing">
        {!progress.startsWith("Couldn't") && <Progress value={percent} className="mb-3 h-2.5" />}
        <p className="text-sm text-muted-foreground">{progress.startsWith("Couldn't") ? progress : "Looking at each file... " + progress}</p>
      </ReportCard>
    )
  const worth = items.filter((i) => savings[i.id]?.[1] === "worth")
  const likely = worth.reduce((s, i) => s + (savings[i.id]?.[0] ?? 0), 0)
  const parts = PARTS.map((p) => {
    const list = items.filter((i) => (savings[i.id]?.[1] ?? "worth") === p.id)
    return { ...p, count: list.length, bytes: list.reduce((s, i) => s + i.size, 0) }
  })
  const total = parts.reduce((s, p) => s + p.bytes, 0) || 1
  return (
    <ReportCard title="What's worth compressing">
      <div role="img" aria-label={parts.map((p) => `${p.title}: ${fmt(p.bytes)}`).join(", ")} className="flex h-4 gap-0.5 overflow-hidden rounded-full bg-muted">
        {parts.map((p) => (p.bytes ? <div key={p.id} className="grow-x h-full" style={{ flexGrow: Math.max(p.bytes, total * 0.02), background: p.color }} /> : null))}
      </div>
      <div className="mt-3 flex flex-wrap gap-x-8 gap-y-2 text-sm">
        {parts.map((p) => (
          <div key={p.id} className="flex items-center gap-2">
            <span className="size-3 rounded-[4px]" style={{ background: p.color }} />
            <span className="font-semibold">{p.title}</span>
            <span className="text-muted-foreground">
              {fmt(p.bytes)}, {p.count.toLocaleString()} file{p.count === 1 ? "" : "s"}
            </span>
          </div>
        ))}
      </div>
      {worth.length > 0 && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-muted-foreground">You could free about {fmt(likely)}. This is an estimate from each file's size and length.</p>
          <Button variant="outline" onClick={() => onPick(worth, "files worth compressing")}>
            Compress these
          </Button>
        </div>
      )}
    </ReportCard>
  )
}
