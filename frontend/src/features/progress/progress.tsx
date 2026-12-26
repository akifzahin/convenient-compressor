import { useEffect, useRef, useState } from "react"
import { Cpu, TriangleAlert, Zap } from "lucide-react"
import { FileList } from "@/features/progress/file-list"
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
  const [card, setCard] = useState<{ on: boolean; failed: boolean } | null>(null)
  const [now, setNow] = useState(Date.now())
  const [tab, setTab] = useState<"files" | "log">("files")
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
        setCard({ on: !!s.card, failed: !!s.card_failed })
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
  const hasVideo = all.some((i) => i.kind === "video")

  const pause = async () => {
    const r = await api<{ paused: boolean }>("/api/pause")
    setPaused(r.paused)
  }
  const stop = async () => {
    if (window.confirm("Stop compressing? Files that are already finished are kept.")) await api("/api/cancel")
  }

  const tiles: [string, string, boolean][] = [
    [fmt(Math.max(0, saved)), "freed up so far", false],
    [good.length.toLocaleString(), "compressed", false],
    [(done.length - good.length - failed).toLocaleString(), "skipped or kept", false],
    [failed.toLocaleString(), "failed", failed > 0],
  ]

  return (
    <div className="max-w-3xl space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="display text-6xl font-extrabold tracking-tight text-data tabular-nums">{shown}%</h1>
          <p className="mt-1 text-muted-foreground">{paused ? "Paused" : left}</p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={pause}>
            {paused ? "Resume" : "Pause"}
          </Button>
          <Button variant="outline" onClick={stop}>
            Stop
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
      </div>

      {card?.failed && (
        <div className="flex gap-3 rounded-lg bg-[var(--warning-bg)] p-4 text-sm">
          <TriangleAlert className="size-5 shrink-0" />
          <p>The graphics card failed, so videos are using the processor, which is much slower. The Log tab says why.</p>
        </div>
      )}

      <section className="rounded-2xl border bg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm text-muted-foreground">Now</h2>
          {hasVideo && card && (
            <span className="flex items-center gap-1.5 rounded-full bg-muted px-2.5 py-0.5 text-sm">
              {card.on ? <Zap className="size-4 text-data" /> : <Cpu className="size-4 text-data" />}
              Videos use the {card.on ? "graphics card" : "processor"}
            </span>
          )}
        </div>
        {cur && curItem ? (
          <>
            <p className="mt-2 truncate text-lg font-semibold">{cur.name}</p>
            <p className="truncate text-sm text-muted-foreground" title={curItem.path}>
              {baseName(dirName(curItem.path))}, {fmt(curItem.size)}
            </p>
            <Progress value={pct} className="mt-3 h-2.5" />
            <p className="mt-2 text-sm text-muted-foreground">
              {pct.toFixed(pct < 10 ? 1 : 0)}% of this file, {fmtDur(fileSeconds)} so far{fileLeft}
            </p>
          </>
        ) : (
          <>
            <p className="mt-2 text-lg font-semibold">{done.length >= total ? "Finishing..." : "Working through the files..."}</p>
            <Progress value={null} className="mt-3 h-2.5" />
          </>
        )}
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
        <div role="tablist" className="mb-3 flex gap-1 border-b">
          {(
            [
              ["files", "Files"],
              ["log", "Log"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={tab === id}
              onClick={() => setTab(id)}
              className={"-mb-px border-b-2 px-4 py-2 text-sm " + (tab === id ? "border-primary font-semibold" : "border-transparent text-muted-foreground")}
            >
              {label}
              {id === "log" && failed > 0 ? ` (${failed} failed)` : ""}
            </button>
          ))}
        </div>
        {tab === "files" ? <FileList items={all} done={done} cur={cur} /> : <RunLog live />}
      </section>

      <p className="text-sm text-muted-foreground">Your originals are not changed while this runs. You can leave it going.</p>
    </div>
  )
}
