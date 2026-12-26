import { useState } from "react"
import { Button } from "@/shared/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/shared/ui/card"
import { Hero } from "@/shared/components/hero"
import { SqueezeBar } from "@/shared/components/squeeze-bar"
import { RunLog } from "@/shared/components/run-log"
import { Tally } from "@/shared/components/tally"
import { api, type DeleteResp } from "@/shared/lib/api"
import { baseName, dirName, fmt } from "@/shared/lib/format"
import { useApp } from "@/shared/lib/store"
import { SpotCheck } from "@/features/results/spot-check"
import { ShutdownNotice } from "@/features/results/shutdown-notice"

const isDone = (s: string) => s === "ok" || s === "warn" || s === "done"

export function Results() {
  const { results, outDirUsed, allItems, recycled, more, reset, patch } = useApp()
  const [msg, setMsg] = useState("")
  const [delMsg, setDelMsg] = useState("")
  const [delDone, setDelDone] = useState(false)

  const list = Object.values(results)
  const compressed = list.filter((r) => (r.status === "ok" || r.status === "warn") && r.new_size != null)
  const before = compressed.reduce((s, r) => s + r.size, 0)
  const saved = compressed.reduce((s, r) => s + r.size - (r.new_size ?? 0), 0)
  const percent = before ? Math.round((saved / before) * 100) : 0
  const others = list.filter((r) => !isDone(r.status))
  const cancelled = list.some((r) => r.status === "cancelled")
  const deletable = list.filter((r) => isDone(r.status) && r.new_path)
  const finished = new Set(list.filter((x) => isDone(x.status)).map((x) => x.id))
  const remaining = Object.values(allItems).filter((i) => !finished.has(i.id)).length

  const backToReport = () => {
    const rest = Object.fromEntries(Object.entries(allItems).filter(([id]) => !finished.has(Number(id)))) as typeof allItems
    patch({ allItems: rest, items: rest, scope: "", results: {}, since: 0, total: 0, outDirUsed: "", step: "report" })
  }

  const first = list.find((r) => r.new_path)
  const folder = outDirUsed || (first?.new_path ? dirName(first.new_path) : "")

  const openFolder = async () => {
    const r = await api<{ error?: string }>("/api/reveal", { path: folder })
    setMsg(r.error ?? "")
  }

  const removeOriginals = async () => {
    if (!window.confirm(`Move ${deletable.length} original file(s) to the Recycle Bin?`)) return
    await api("/api/allowdelete", { on: true })
    const r = await api<DeleteResp>("/api/delete", { ids: deletable.map((x) => x.id), permanent: false })
    await api("/api/allowdelete", { on: false })
    if (r.error) {
      setDelMsg(r.error)
      return
    }
    const okCount = (r.results ?? []).filter((x) => x.ok).length
    const bad = (r.results ?? []).filter((x) => !x.ok)
    setDelMsg(
      `${okCount} original${okCount === 1 ? "" : "s"} moved to the Recycle Bin.` +
        (bad.length ? ` ${bad.length} kept because the safety check failed: ${bad[0].msg ?? ""}` : ""),
    )
    setDelDone(true)
  }

  const tiles: [string, string][] = [
    [before ? percent + "%" : "-", "smaller"],
    [String(compressed.length), "files compressed"],
  ]
  if (others.length) tiles.push([String(others.length), "skipped or kept"])

  return (
    <div className="max-w-3xl">
      <h1 className="display text-4xl font-extrabold tracking-tight sm:text-5xl">{cancelled ? "Stopped" : "Squeezed."}</h1>
      <p className="mt-2 mb-6 text-muted-foreground">
        {cancelled ? "Finished files are remembered, so you can run it again later." : "Your smaller copies are ready."}
      </p>

      {more.after === "shutdown" && !cancelled && <ShutdownNotice />}

      <Card>
        <CardContent className="space-y-6">
          <Hero bytes={Math.max(0, saved)} label="freed up" />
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

          {folder && (
            <div className="rounded-lg border p-4">
              <div className="font-semibold">Where are my files?</div>
              {outDirUsed ? (
                <p className="mt-1 text-sm text-muted-foreground">Your smaller copies are in this folder:</p>
              ) : (
                <p className="mt-1 text-sm text-muted-foreground">
                  Each smaller copy is saved next to its original, with a short tag added to the name
                  {first?.new_path ? ` (for example ${baseName(first.new_path)})` : ""}. Folder of the first one:
                </p>
              )}
              <p className="mt-2 rounded bg-muted px-2 py-1.5 font-mono text-sm break-all">{folder}</p>
              <div className="mt-3 flex items-center gap-3">
                <Button variant="outline" onClick={openFolder}>
                  Open the folder
                </Button>
                {msg && <span className="text-sm text-destructive">{msg}</span>}
              </div>
            </div>
          )}

          <details open={list.some((r) => r.status === "error")}>
            <summary className="cursor-pointer text-sm text-muted-foreground">Show the log</summary>
            <div className="mt-2">
              <RunLog />
            </div>
          </details>

          <details>
            <summary className="cursor-pointer text-sm text-muted-foreground">Show every file</summary>
            <div className="mt-2 max-h-64 overflow-auto rounded-lg bg-muted/50 text-sm">
              {list.map((r) => (
                <div key={r.id} className="flex gap-3 border-b border-border px-3 py-1.5 last:border-0">
                  <span className="flex-1 truncate">{r.name}</span>
                  <span className="whitespace-nowrap text-muted-foreground">
                    {r.new_size != null && (r.status === "ok" || r.status === "warn")
                      ? `${fmt(r.size)} to ${fmt(r.new_size)}`
                      : r.msg || r.status}
                  </span>
                </div>
              ))}
            </div>
          </details>

          <div className="flex flex-wrap justify-end gap-2">
            {remaining > 0 && (
              <Button size="lg" onClick={backToReport}>
                Back to the report ({remaining} left)
              </Button>
            )}
            <Button size="lg" variant={remaining > 0 ? "outline" : "default"} onClick={reset}>
              {remaining > 0 ? "Start over" : "Compress more"}
            </Button>
          </div>
        </CardContent>
      </Card>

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

      {!recycled && deletable.length > 0 && !delDone && <SpotCheck done={deletable} />}

      {!recycled && deletable.length > 0 && (
        <Card className="mt-4">
          <CardHeader>
            <CardTitle>Free up the space</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <p className="text-sm text-muted-foreground">
              {deletable.length} original{deletable.length === 1 ? "" : "s"} (
              {fmt(deletable.reduce((s, r) => s + r.size, 0))}) can be removed now that the smaller copies exist. Each one is
              checked against its copy first, and goes to the Recycle Bin so you can restore it.
            </p>
            {delMsg && <p className="rounded-lg bg-[var(--warning-bg)] p-3 text-sm">{delMsg}</p>}
            <Button variant="outline" disabled={delDone} onClick={removeOriginals}>
              Move originals to Recycle Bin
            </Button>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
