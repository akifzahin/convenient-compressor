import { useEffect, useRef, useState } from "react"
import { TriangleAlert } from "lucide-react"
import { FileList } from "@/features/progress/file-list"
import { SqueezeStage } from "@/features/progress/squeeze-stage"
import { RunLog } from "@/shared/components/run-log"
import { Button } from "@/shared/ui/button"
import { Progress } from "@/shared/ui/progress"
import { api, sleep, type Cur, type StatusResp } from "@/shared/lib/api"
import { baseName, dirName, fmt, fmtDur } from "@/shared/lib/format"
import { useApp } from "@/shared/lib/store"

export function ProgressScreen() {
  const { items, results, startedAt, patch } = useApp()
  const [cur, setCur] = useState<Cur | null>(null)
  const [total, setTotal] = useState(useApp.getState().total)
  const [paused, setPaused] = useState(false)
  const [stopping, setStopping] = useState(false)
  const [cardFailed, setCardFailed] = useState(false)
  const [now, setNow] = useState(Date.now())
  const order = useRef<number[]>(Object.keys(useApp.getState().results).map(Number))

  useEffect(() => {
    let alive = true
    void (async () => {
      while (alive) {
        const s = await api<StatusResp>("/api/status", { since: useApp.getState().since })
        if (!alive) return
        if (s.results.length) {
          const merged = { ...useApp.getState().results }
          for (const r of s.results) {
            if (!merged[r.id]) order.current.push(r.id)
            merged[r.id] = r
          }
          patch({ results: merged, since: s.done })
        }
        setCur(s.cur)
        setTotal(s.total || useApp.getState().total)
        setPaused(s.paused)
        setCardFailed(!!s.card_failed)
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
  const done = order.current.map((id) => results[id]).filter(Boolean)
  const allBytes = all.reduce((s, i) => s + i.size, 0)
  const doneBytes = done.reduce((s, r) => s + r.size, 0)
  const curItem = cur ? items[cur.id] : undefined
  const pct = cur?.pct ?? 0
  const workedBytes = doneBytes + (curItem ? (curItem.size * pct) / 100 : 0)
  const frac = allBytes ? Math.min(1, workedBytes / allBytes) : done.length / Math.max(1, total)
  const shown = frac * 100 < 10 ? (frac * 100).toFixed(1) : String(Math.round(frac * 100))
  const good = done.filter((r) => (r.status === "ok" || r.status === "warn") && r.new_size != null)
  const failed = done.filter((r) => r.status === "error").length
  const saved = good.reduce((s, r) => s + r.size - (r.new_size ?? 0), 0)
  const elapsed = (now - startedAt) / 1000
  const left = frac > 0.005 && elapsed > 20 ? "about " + fmtDur((elapsed * (1 - frac)) / frac) + " left" : "working out the time left"
  const fileSeconds = cur?.seconds ?? 0
  const fileLeft = pct > 2 && fileSeconds > 5 ? ", about " + fmtDur((fileSeconds * (100 - pct)) / pct) + " left" : ""

  const pause = async () => {
    const r = await api<{ paused: boolean }>("/api/pause")
    setPaused(r.paused)
  }
  const stop = async () => {
    if (!window.confirm("Stop compressing? Files that are already finished are kept.")) return
    setStopping(true)
    await api("/api/cancel")
  }

  const tiles: [string, string, boolean][] = [
    [fmt(Math.max(0, saved)), "saved so far", false],
    [good.length.toLocaleString(), "compressed", false],
    [(done.length - good.length - failed).toLocaleString(), "skipped or kept", false],
    [failed.toLocaleString(), "failed", failed > 0],
  ]

  return (
    <div className="max-w-3xl space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="display text-6xl font-extrabold tracking-tight text-data tabular-nums">{shown}%</h1>
          <p className="mt-1 text-muted-foreground">{stopping ? "Stopping..." : paused ? "Paused" : left}</p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={pause}>
            {paused ? "Resume" : "Pause"}
          </Button>
          <Button variant="outline" onClick={stop} disabled={stopping}>
            {stopping ? "Stopping..." : "Stop"}
          </Button>
        </div>
      </div>

      <div>
        <Progress value={frac * 100} className="h-3" />
        <div className="mt-2 flex flex-wrap justify-between gap-2 text-sm text-muted-foreground">
          <span>
            {done.length.toLocaleString()} of {total.toLocaleString()} files, {fmt(workedBytes)} of {fmt(allBytes)}
          </span>
          <span>running {fmtDur(elapsed)}</span>
        </div>
        <p className="mt-1 truncate text-sm" title={curItem?.path}>
          {cur && curItem ? (
            <>
              <span className="font-semibold">{cur.name}</span>
              <span className="text-muted-foreground">
                {" "}
                in {baseName(dirName(curItem.path))}: {cur.testing ? "testing short pieces first" : `${pct.toFixed(pct < 10 ? 1 : 0)}% of this file${fileLeft}`}
              </span>
            </>
          ) : (
            <span className="text-muted-foreground">{done.length >= total ? "Finishing..." : "Working through the files..."}</span>
          )}
        </p>
      </div>

      {cardFailed && (
        <div className="flex gap-3 rounded-lg bg-[var(--warning-bg)] p-4 text-sm">
          <TriangleAlert className="size-5 shrink-0" />
          <p>The graphics card failed, so videos are using the processor, which is much slower. The log below says why.</p>
        </div>
      )}

      <SqueezeStage cur={cur} done={done} items={items} />

      <section>
        <h2 className="mb-2 font-semibold">Log</h2>
        <RunLog live />
      </section>

      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        {tiles.map(([big, small, bad]) => (
          <div key={small} className="rounded-lg bg-secondary p-4">
            <div className={"text-2xl font-bold tracking-tight tabular-nums " + (bad ? "text-destructive" : "")}>{big}</div>
            <div className="text-sm text-muted-foreground">{small}</div>
          </div>
        ))}
      </div>

      <section>
        <h2 className="mb-2 font-semibold">Files</h2>
        <FileList items={all} done={done} cur={cur} />
      </section>

      <p className="text-sm text-muted-foreground">Your originals are not changed while this runs. You can leave it going.</p>
    </div>
  )
}
