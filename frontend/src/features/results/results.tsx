import { useState } from "react"
import { FileName } from "@/shared/components/file-name"
import { FolderOpen } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/shared/ui/card"
import { Progress } from "@/shared/ui/progress"
import { Hero } from "@/shared/components/hero"
import { SqueezeBar } from "@/shared/components/squeeze-bar"
import { RunLog } from "@/shared/components/run-log"
import { Tally } from "@/shared/components/tally"
import { api, type DeleteResp, type StartResp } from "@/shared/lib/api"
import { baseName, dirName, fmt } from "@/shared/lib/format"
import { useApp } from "@/shared/lib/store"
import { ShutdownNotice } from "@/features/results/shutdown-notice"

const isDone = (s: string) => s === "ok" || s === "warn" || s === "done"

export function Results() {
  const { results, earlier, lastStart, outDirUsed, allItems, recycled, more, patch } = useApp()
  const [msg, setMsg] = useState("")
  const [delMsg, setDelMsg] = useState("")
  const [movedIds, setMovedIds] = useState<number[]>([])
  const [moving, setMoving] = useState<{ stage: string; done: number; total: number } | null>(null)

  const all = { ...earlier, ...results }
  const list = Object.values(all)
  const testSkipped = list.filter((r) => r.test_skip)
  const compressed = list.filter((r) => (r.status === "ok" || r.status === "warn") && r.new_size != null)
  const before = compressed.reduce((s, r) => s + r.size, 0)
  const saved = compressed.reduce((s, r) => s + r.size - (r.new_size ?? 0), 0)
  const percent = before ? Math.round((saved / before) * 100) : 0
  const others = list.filter((r) => !isDone(r.status))
  const cancelled = list.some((r) => r.status === "cancelled")
  const deletable = list.filter((r) => isDone(r.status) && r.new_path && !movedIds.includes(r.id))
  const delDone = movedIds.length > 0
  const finished = new Set(list.filter((x) => isDone(x.status)).map((x) => x.id))
  const remaining = Object.values(allItems).filter((i) => !finished.has(i.id)).length

  const backToReport = () => {
    const rest = Object.fromEntries(Object.entries(allItems).filter(([id]) => !finished.has(Number(id)))) as typeof allItems
    patch({ allItems: rest, items: rest, scope: "", results: {}, earlier: {}, since: 0, total: 0, outDirUsed: "", step: "report" })
  }

  const copied = list.filter((r) => r.copied).length
  const freed = delDone || !!recycled

  // Keeps the folders you picked, so you can change them and go again.
  const backToSelect = () => patch({ step: "select", items: {}, allItems: {}, scope: "", results: {}, earlier: {}, since: 0, total: 0, outDirUsed: "" })

  const first = list.find((r) => r.new_path)
  const folder = outDirUsed || (first?.new_path ? dirName(first.new_path) : "")

  const compressAnyway = async (id: number) => {
    if (!lastStart || !allItems[id]) return
    const kept = Object.fromEntries(Object.entries(all).filter(([k]) => Number(k) !== id))
    const opts = { ...(lastStart.opts as object), skip_test: false, skip_efficient: false, recycle: false, stop_after: 0, after: "none" }
    const r = await api<StartResp>("/api/start", { ...lastStart, ids: [id], opts, force: true })
    if (r.error) {
      setMsg(r.error)
      return
    }
    patch({ step: "progress", items: { [id]: allItems[id] }, earlier: kept, results: {}, since: 0, total: 1, recycled: null, startedAt: Date.now() })
  }

  const openFolder = async () => {
    const r = await api<{ error?: string }>("/api/reveal", { path: folder })
    setMsg(r.error ?? "")
  }

  const removeOriginals = async () => {
    if (!window.confirm(`Move ${deletable.length} original file(s) to the Recycle Bin?`)) return
    setDelMsg("")
    setMoving({ stage: "checking", done: 0, total: deletable.length })
    const timer = setInterval(async () => {
      const p = await api<{ running: boolean; stage: string; done: number; total: number }>("/api/deletestatus")
      if (p.running) setMoving((m) => m && p)
    }, 500)
    try {
      await api("/api/allowdelete", { on: true })
      const r = await api<DeleteResp>("/api/delete", { ids: deletable.map((x) => x.id), permanent: false })
      await api("/api/allowdelete", { on: false })
      if (r.error) {
        setDelMsg(r.error)
        return
      }
      const good = (r.results ?? []).filter((x) => x.ok).map((x) => x.id)
      const bad = (r.results ?? []).filter((x) => !x.ok)
      setDelMsg(
        `${good.length} original${good.length === 1 ? "" : "s"} moved to the Recycle Bin.` +
          (bad.length ? ` ${bad.length} kept: ${bad[0].msg ?? ""}` : ""),
      )
      setMovedIds((ids) => [...ids, ...good])
    } finally {
      clearInterval(timer)
      setMoving(null)
    }
  }

  const tiles: [string, string][] = [
    [before ? percent + "%" : "-", "smaller"],
    [String(compressed.length), "files compressed"],
  ]
  if (others.length) tiles.push([String(others.length), "skipped or kept"])
  if (copied) tiles.push([String(copied), "copied as they were"])

  return (
    <div className="max-w-3xl">
      <h1 className="display text-4xl font-extrabold tracking-tight sm:text-5xl">{cancelled ? "Stopped" : "Compression complete"}</h1>
      <p className="mt-2 mb-6 text-muted-foreground">
        {cancelled ? "Finished files are remembered, so you can run it again later." : "Your smaller copies are ready."}
      </p>

      {more.after === "shutdown" && !cancelled && <ShutdownNotice />}

      <Card>
        <CardContent className="space-y-6">
          <Hero bytes={Math.max(0, saved)} label={freed ? "freed once you empty the Recycle Bin" : "can be freed"} />
          <SqueezeBar before={before} after={before ? before - saved : null} />
          <Tally />
          <div className="grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-2.5">
            {tiles.map(([big, small]) => (
              <div key={small} className="rounded-lg bg-secondary p-4">
                <div className="text-2xl font-bold tracking-tight">{big}</div>
                <div className="text-sm text-muted-foreground">{small}</div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {testSkipped.length > 0 && (
        <Card className="mt-4">
          <CardHeader>
            <CardTitle>Left alone after a short test</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <p className="text-muted-foreground">Compressing these would probably save almost nothing.</p>
            <div className="max-h-64 overflow-auto">
              {testSkipped.map((r) => (
                <div key={r.id} className="flex items-center gap-3 border-b border-border py-1.5 last:border-0">
                  <span className="flex min-w-0 flex-1">
                    <FileName id={r.id} name={r.name} />
                  </span>
                  <span className="whitespace-nowrap text-muted-foreground">{fmt(r.size)}</span>
                  <Button variant="outline" size="sm" onClick={() => compressAnyway(r.id)}>
                    Compress anyway
                  </Button>
                </div>
              ))}
            </div>
            {msg && !folder && <p className="text-destructive">{msg}</p>}
          </CardContent>
        </Card>
      )}

      {folder && (
        <div className="mt-4 rounded-xl border bg-card p-4">
          <div className="font-semibold">Where are my files?</div>
          {outDirUsed ? (
            <p className="mt-1 text-sm text-muted-foreground">Your smaller copies are in this folder:</p>
          ) : (
            <p className="mt-1 text-sm text-muted-foreground">
              Each smaller copy is saved next to its original, with a short tag added to the name
              {first?.new_path ? ` (for example ${baseName(first.new_path)})` : ""}. Folder of the first one:
            </p>
          )}
          <button
            type="button"
            title="Open this folder"
            onClick={openFolder}
            className="mt-2 flex w-full items-center gap-2 rounded bg-muted px-2 py-1.5 text-left font-mono text-sm break-all text-primary underline hover:bg-accent"
          >
            <FolderOpen className="size-4 shrink-0" />
            {folder}
          </button>
          {msg && <p className="mt-2 text-sm text-destructive">{msg}</p>}
        </div>
      )}

      {recycled && (
        <Card className="mt-4">
          <CardHeader>
            <CardTitle>Originals moved to the Recycle Bin</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm text-muted-foreground">
            <p>
              {recycled.ok} moved. The space is freed when you empty the Recycle Bin.
              {recycled.failed > 0 && ` ${recycled.failed} kept because the safety check failed: ${recycled.msg}`}
            </p>
          </CardContent>
        </Card>
      )}

      {!recycled && (deletable.length > 0 || delMsg) && (
        <Card className="mt-4">
          <CardHeader>
            <CardTitle>Free up the space</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <p className="text-sm text-muted-foreground" hidden={!deletable.length}>
              {deletable.length} original{deletable.length === 1 ? "" : "s"} (
              {fmt(deletable.reduce((s, r) => s + r.size, 0))}) can be removed now that the smaller copies exist. Each one is
              checked against its copy first, and goes to the Recycle Bin so you can restore it.
            </p>
            {delMsg && <p className="rounded-lg bg-[var(--warning-bg)] p-3 text-sm">{delMsg}</p>}
            {moving ? (
              <div className="space-y-1.5">
                <Progress value={moving.total ? (moving.done / moving.total) * 100 : 0} />
                <p className="text-sm">
                  {moving.stage === "checking" ? "Checking the copies" : "Moving originals"}: {moving.done} of {moving.total}
                </p>
              </div>
            ) : (
              deletable.length > 0 && (
                <Button variant="outline" onClick={removeOriginals}>
                  Move originals to Recycle Bin
                </Button>
              )
            )}
          </CardContent>
        </Card>
      )}

      <section className="mt-4">
        <h2 className="mb-2 font-semibold">Log</h2>
        <RunLog />
      </section>

      <details className="mt-4">
        <summary className="cursor-pointer text-sm text-muted-foreground">Show every file</summary>
        <div className="mt-2 max-h-64 overflow-auto rounded-lg bg-muted/50 text-sm">
          {list.map((r) => (
            <div key={r.id} className="flex gap-3 border-b border-border px-3 py-1.5 last:border-0">
              <span className="flex min-w-0 flex-1">
                <FileName id={r.id} name={r.name} />
              </span>
              <span className="whitespace-nowrap text-muted-foreground">
                {r.new_size != null && (r.status === "ok" || r.status === "warn")
                  ? `${fmt(r.size)} to ${fmt(r.new_size)}`
                  : r.msg || r.status}
              </span>
            </div>
          ))}
        </div>
      </details>

      <div className="mt-6 flex flex-wrap justify-end gap-2">
        {remaining > 0 && (
          <Button size="lg" onClick={backToReport}>
            Back to the report ({remaining} left)
          </Button>
        )}
        <Button size="lg" variant={remaining > 0 ? "outline" : "default"} onClick={backToSelect}>
          Go back to select
        </Button>
      </div>
    </div>
  )
}
