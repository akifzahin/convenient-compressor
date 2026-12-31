import { useEffect, useState, type ReactNode } from "react"
import { FileName } from "@/shared/components/file-name"
import { Check, ChevronDown, FolderOpen } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/shared/ui/card"
import { Progress } from "@/shared/ui/progress"
import { RunLog } from "@/shared/components/run-log"
import { api, type DeleteResp, type ResultItem, type StartResp } from "@/shared/lib/api"
import { baseName, dirName, fmt } from "@/shared/lib/format"
import { cn } from "@/shared/lib/utils"
import { useApp } from "@/shared/lib/store"
import { ShutdownNotice } from "@/features/results/shutdown-notice"

const isDone = (s: string) => s === "ok" || s === "warn" || s === "done"

// Why a file got no smaller copy, in plain words.
function reason(r: ResultItem): string {
  const msg = r.msg ?? ""
  if (r.status === "error") return "⚠️ Had a problem"
  if (r.status === "cancelled") return "⏸️ Not reached before you stopped"
  if (/Ultra HDR|Motion Photo|HDR video/.test(msg)) return "📸 Special phone photos and HDR videos (protected)"
  if (r.status === "kept" || r.test_skip || /already|smaller than/i.test(msg)) return "📦 Already small enough"
  return "❔ Skipped for another reason"
}

// One numbered step: the number turns into a tick once it is done.
function Step({ n, title, done, waiting, children }: { n: number; title: string; done?: boolean; waiting?: boolean; children: ReactNode }) {
  return (
    <section className={cn("mt-4 flex gap-4 rounded-2xl border bg-card p-5", waiting && "opacity-50")}>
      <span className={cn("grid size-8 shrink-0 place-items-center rounded-full font-bold text-white", done ? "bg-data" : "bg-primary")}>
        {done ? <Check className="size-4" /> : n}
      </span>
      <div className="min-w-0 flex-1 space-y-3">
        <h2 className="pt-0.5 text-lg font-semibold">{title}</h2>
        {children}
      </div>
    </section>
  )
}

// A line that opens to show more.
function More({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="group mt-2 rounded-xl border">
      <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 font-medium">
        {title}
        <ChevronDown className="size-4 transition-transform group-open:rotate-180" />
      </summary>
      <div className="border-t p-3">{children}</div>
    </details>
  )
}

export function Results() {
  const { results, earlier, lastStart, outDirUsed, allItems, recycled, more, patch } = useApp()
  const [msg, setMsg] = useState("")
  const [delMsg, setDelMsg] = useState("")
  const [tally, setTally] = useState<{ files: number; saved: number } | null>(null)
  useEffect(() => void api<{ files: number; saved: number }>("/api/tally").then(setTally), [])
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
    const opts = { ...(lastStart.opts as object), skip_test: false, skip_efficient: false, recycle: false, replace: false, stop_after: 0, after: "none" }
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

  const reasons = Object.entries(
    others.reduce<Record<string, number>>((n, r) => ({ ...n, [reason(r)]: (n[reason(r)] ?? 0) + 1 }), {}),
  ).sort((x, y) => y[1] - x[1])
  const deletableBytes = deletable.reduce((sum, r) => sum + r.size, 0)

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="display text-4xl font-extrabold tracking-tight sm:text-5xl">
        {cancelled ? "Stopped" : percent > 0 ? `Done! Your copies are ${percent}% smaller 🎉` : "Done! 🎉"}
      </h1>
      <p className="mt-2 mb-6 text-muted-foreground">
        {cancelled
          ? `Finished files are remembered, so you can run it again later.${recycled?.replaced && recycled.ok ? ` ${recycled.ok} original${recycled.ok === 1 ? " was" : "s were"} already deleted.` : ""}`
          : recycled?.replaced
            ? "Originals with a checked copy were deleted as it went."
            : freed
            ? "Your originals are in the Recycle Bin."
            : "Your originals are still here. Nothing has been deleted."}
      </p>

      {more.after === "shutdown" && !cancelled && <ShutdownNotice />}

      {compressed.length > 0 && (
        <section className="flex items-center gap-3 rounded-2xl border bg-card p-5 text-center">
          <div className="flex-1 rounded-xl bg-secondary p-3">
            <div className="text-sm text-muted-foreground">
              {compressed.length.toLocaleString()} original{compressed.length === 1 ? "" : "s"}
            </div>
            <div className="text-2xl font-bold whitespace-nowrap">{fmt(before)}</div>
          </div>
          <span aria-hidden>→</span>
          <div className="flex-1 rounded-xl bg-secondary p-3">
            <div className="text-sm text-muted-foreground">Smaller copies</div>
            <div className="text-2xl font-bold whitespace-nowrap text-data">{fmt(before - saved)}</div>
          </div>
        </section>
      )}

      {folder && (
        <Step n={1} title="Check your copies">
          <p className="text-sm text-muted-foreground">
            {outDirUsed
              ? "Open a few and make sure they look good."
              : `Each copy is next to its original${first?.new_path ? ` (for example ${baseName(first.new_path)})` : ""}. Open a few and check them.`}
          </p>
          <button
            type="button"
            title="Open this folder"
            onClick={openFolder}
            className="flex w-full items-center gap-2 rounded-xl border px-3 py-2.5 text-left text-sm font-medium break-all hover:bg-accent"
          >
            <FolderOpen className="size-4 shrink-0" />
            {folder}
          </button>
          {msg && <p className="text-sm text-destructive">{msg}</p>}
        </Step>
      )}

      {(recycled || deletable.length > 0 || delDone || delMsg) && (
        <>
          <Step n={2} title="Remove the big originals" done={freed}>
            {recycled ? (
              <p className="text-sm text-muted-foreground">
                {recycled.ok} {recycled.replaced ? "deleted for good as it went." : "moved to the Recycle Bin."}
                {recycled.failed > 0 && ` ${recycled.failed} kept because the safety check failed: ${recycled.msg}`}
              </p>
            ) : (
              <>
                {deletable.length > 0 && !moving && (
                  <p className="text-sm text-muted-foreground">
                    {fmt(deletableBytes)} of originals. Each copy is checked first. Originals go to the Recycle Bin, so you can restore them.
                  </p>
                )}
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
                    <Button size="lg" className="h-auto w-full py-2.5 whitespace-normal" onClick={removeOriginals}>
                      Move {deletable.length.toLocaleString()} original{deletable.length === 1 ? "" : "s"} to Recycle Bin
                    </Button>
                  )
                )}
              </>
            )}
          </Step>
          {!recycled?.replaced && (
            <Step n={3} title="Empty the Recycle Bin" waiting={!freed}>
              <p className="text-sm text-muted-foreground">
                Only then do you get <span className="font-semibold text-data">{fmt(Math.max(0, saved))}</span> back.
              </p>
            </Step>
          )}
        </>
      )}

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

      {others.length > 0 && (
        <section className="mt-4 rounded-2xl border bg-card p-5">
          <div className="flex items-center gap-4">
            <span className="display text-4xl font-extrabold text-primary tabular-nums">{others.length.toLocaleString()}</span>
            <div>
              <h2 className="text-lg font-semibold">{copied ? "Copied without shrinking" : "Left as they are"}</h2>
              <p className="text-sm text-muted-foreground">
                {copied === others.length ? "Nothing lost. They're in your folder too." : "Their originals are untouched."}
              </p>
            </div>
          </div>
          {reasons.map(([why, n]) => (
            <div key={why} className="mt-3 text-sm">
              <div className="flex justify-between gap-3">
                <span>{why}</span>
                <span className="font-semibold tabular-nums">{n.toLocaleString()}</span>
              </div>
              <div className="mt-1 h-1.5 rounded-full bg-muted">
                <div className="h-full rounded-full bg-data" style={{ width: `${(n / others.length) * 100}%` }} />
              </div>
            </div>
          ))}
          <div className="mt-3">
            <More title="See these files">
              <Files list={others} />
            </More>
          </div>
        </section>
      )}

      <section className="mt-4 rounded-2xl border bg-card p-5">
        {!!tally?.files && (
          <>
            <h2 className="font-semibold">🏆 All your runs</h2>
            <div className="mt-2 mb-1 flex gap-3">
              <div className="flex-1 rounded-xl bg-secondary p-3">
                <div className="text-xl font-bold whitespace-nowrap text-data">{fmt(tally.saved)}</div>
                <div className="text-sm text-muted-foreground">smaller in total</div>
              </div>
              <div className="flex-1 rounded-xl bg-secondary p-3">
                <div className="text-xl font-bold text-data">{tally.files.toLocaleString()}</div>
                <div className="text-sm text-muted-foreground">files shrunk</div>
              </div>
            </div>
          </>
        )}
        <More title="Every file">
          <Files list={list} />
        </More>
        <More title="Log">
          <RunLog />
        </More>
      </section>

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

function Files({ list }: { list: ResultItem[] }) {
  return (
    <div className="max-h-64 overflow-auto rounded-lg bg-muted/50 text-sm">
      {list.map((r) => (
        <div key={r.id} className="flex gap-3 border-b border-border px-3 py-1.5 last:border-0">
          <span className="flex min-w-0 flex-1">
            <FileName id={r.id} name={r.name} />
          </span>
          <span className="whitespace-nowrap text-muted-foreground">
            {r.new_size != null && (r.status === "ok" || r.status === "warn") ? `${fmt(r.size)} to ${fmt(r.new_size)}` : r.msg || r.status}
          </span>
        </div>
      ))}
    </div>
  )
}
