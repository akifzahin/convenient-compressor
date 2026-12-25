import { useEffect, useState } from "react"
import { Button } from "@/shared/ui/button"
import { Card, CardContent } from "@/shared/ui/card"
import { Progress } from "@/shared/ui/progress"
import { Hero } from "@/shared/components/hero"
import { SqueezeBar } from "@/shared/components/squeeze-bar"
import { api, sleep, type Cur, type StatusResp } from "@/shared/lib/api"
import { fmt, fmtDur } from "@/shared/lib/format"
import { useApp } from "@/shared/lib/store"

export function ProgressScreen() {
  const { items, results, startedAt, patch } = useApp()
  const [cur, setCur] = useState<Cur | null>(null)
  const [done, setDone] = useState(0)
  const [total, setTotal] = useState(useApp.getState().total)
  const [paused, setPaused] = useState(false)
  const [now, setNow] = useState(Date.now())

  useEffect(() => {
    let alive = true
    void (async () => {
      while (alive) {
        const s = await api<StatusResp>("/api/status", { since: useApp.getState().since })
        if (!alive) return
        if (s.results.length) {
          const merged = { ...useApp.getState().results }
          for (const r of s.results) merged[r.id] = r
          patch({ results: merged, since: s.done })
        }
        setCur(s.cur)
        setDone(s.done)
        setTotal(s.total || useApp.getState().total)
        setPaused(s.paused)
        setNow(Date.now())
        if (!s.running) {
          patch({ step: "results", recycled: s.recycled ?? null })
          return
        }
        await sleep(700)
      }
    })()
    return () => {
      alive = false
    }
  }, [patch])

  const all = Object.values(items)
  const allBytes = all.reduce((s, i) => s + i.size, 0)
  const doneList = Object.values(results)
  const doneBytes = doneList.reduce((s, r) => s + r.size, 0)
  const curItem = cur ? items[cur.id] : undefined
  const curBytes = curItem ? (curItem.size * (cur?.pct ?? 0)) / 100 : 0
  const frac = allBytes ? Math.min(1, (doneBytes + curBytes) / allBytes) : done / Math.max(1, total)
  const compressed = doneList.filter((r) => (r.status === "ok" || r.status === "warn") && r.new_size != null)
  const saved = compressed.reduce((s, r) => s + r.size - (r.new_size ?? 0), 0)
  const liveBefore = compressed.reduce((s, r) => s + r.size, 0)
  const elapsed = (now - startedAt) / 1000
  const eta = frac > 0.03 && elapsed > 5 ? fmtDur((elapsed * (1 - frac)) / frac) + " left" : ""

  const pause = async () => {
    const r = await api<{ paused: boolean }>("/api/pause")
    setPaused(r.paused)
  }
  const stop = async () => {
    if (window.confirm("Stop compressing? Files that are already finished are kept.")) await api("/api/cancel")
  }

  return (
    <div className="max-w-3xl">
      <Hero value={String(Math.round(frac * 100))} unit="%" />
      <p className="mt-2 truncate text-lg text-muted-foreground">
        {paused ? "Paused" : cur ? cur.name : done >= total ? "Finishing..." : "Working..."}
      </p>
      <Progress value={frac * 100} className="mt-4" />
      <div className="mt-2 flex justify-between text-sm text-muted-foreground">
        <span>
          {done} of {total} files{cur?.pct ? `, current ${Math.round(cur.pct)}%` : ""}
        </span>
        <span>{eta}</span>
      </div>

      <Card className="mt-8">
        <CardContent className="space-y-4">
          <div>
            <div className="display text-3xl font-bold tracking-tight">{fmt(Math.max(0, saved))}</div>
            <div className="mb-3 text-sm text-muted-foreground">freed up so far</div>
            <SqueezeBar before={liveBefore} after={liveBefore ? liveBefore - saved : null} />
          </div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-sm text-muted-foreground">Nothing is deleted. You can leave this running.</span>
            <div className="flex gap-2">
              <Button variant="outline" onClick={pause}>
                {paused ? "Resume" : "Pause"}
              </Button>
              <Button variant="outline" onClick={stop}>
                Stop
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
