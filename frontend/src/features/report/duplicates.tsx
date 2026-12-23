import { useState } from "react"
import { CheckCircle2, Copy, Loader2 } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Checkbox } from "@/shared/ui/checkbox"
import { api, sleep } from "@/shared/lib/api"
import { baseName, dirName, fmt } from "@/shared/lib/format"
import { cn } from "@/shared/lib/utils"

interface DupFile {
  p: string
  ns: number
  gone?: boolean
}
interface DupGroup {
  id: number
  size: number
  files: DupFile[]
}
type State =
  | { phase: "idle" }
  | { phase: "busy"; text: string; pct: number }
  | { phase: "done"; groups: DupGroup[]; wasted: number }
  | { phase: "error"; text: string }

const PAGE = 12
const key = (group: number, index: number) => group + ":" + index
const live = (g: DupGroup) => g.files.filter((f) => !f.gone).length

// Lists the folders, then compares files that have the same size. Gives back the groups, or a message when it fails.
async function scan(
  folders: string[],
  recursive: boolean,
  say: (text: string, pct: number) => void,
): Promise<{ groups: DupGroup[]; wasted: number } | string> {
  const r = await api<{ error?: string }>("/api/rscan", { folders, recursive, outdir: "" })
  if (r.error) return r.error
  for (;;) {
    await sleep(700)
    const s = await api<{ state: string; phase: string; error: string }>("/api/rstatus")
    if (s.state === "done") break
    if (s.state === "error" || s.error) return s.error || "The scan failed."
    say(s.phase || "Looking...", 0)
  }
  const d = await api<{ error?: string }>("/api/dscan")
  if (d.error) return d.error
  for (;;) {
    await sleep(800)
    const s = await api<{ state: string; phase: string; error: string; done: number; total: number; wasted: number; groups: DupGroup[] }>("/api/dstatus")
    if (s.state === "done") return { groups: s.groups, wasted: s.wasted }
    if (s.state === "cancelled") return "The check was cancelled."
    if (s.state === "error" || s.error) return s.error || "The check failed."
    say(s.phase || "Comparing...", s.total ? s.done / s.total : 0)
  }
}

// By default every copy except the oldest one is ticked for removal.
function defaultPicks(groups: DupGroup[]): Set<string> {
  const picks = new Set<string>()
  for (const g of groups) {
    let first = true
    g.files.forEach((f, i) => {
      if (f.gone) return
      if (first) first = false
      else picks.add(key(g.id, i))
    })
  }
  return picks
}

export function Duplicates({
  folders,
  recursive,
  onRemoved,
}: {
  folders: string[]
  recursive: boolean
  onRemoved: (paths: string[]) => void
}) {
  const [state, setState] = useState<State>({ phase: "idle" })
  const [open, setOpen] = useState(false)
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [shown, setShown] = useState(PAGE)
  const [confirm, setConfirm] = useState(false)
  const [working, setWorking] = useState(false)
  const [note, setNote] = useState("")

  const start = async () => {
    setNote("")
    setOpen(false)
    setState({ phase: "busy", text: "Listing files...", pct: 0 })
    const r = await scan(folders, recursive, (text, pct) => setState({ phase: "busy", text, pct }))
    if (typeof r === "string") {
      setState({ phase: "error", text: r })
      return
    }
    setPicked(defaultPicks(r.groups))
    setShown(PAGE)
    setState({ phase: "done", groups: r.groups, wasted: r.wasted })
  }

  const groups = state.phase === "done" ? state.groups.filter((g) => live(g) > 1) : []
  let selected = 0
  let freed = 0
  for (const g of groups) {
    g.files.forEach((_, i) => {
      if (picked.has(key(g.id, i))) {
        selected += 1
        freed += g.size
      }
    })
  }

  // One copy of every file always has to stay, so the last unticked copy cannot be ticked.
  const toggle = (g: DupGroup, i: number) => {
    const k = key(g.id, i)
    if (!picked.has(k)) {
      const staying = g.files.filter((f, j) => !f.gone && j !== i && !picked.has(key(g.id, j))).length
      if (staying === 0) {
        setNote("One copy of every file has to stay.")
        return
      }
    }
    setNote("")
    setPicked((prev) => {
      const next = new Set(prev)
      if (next.has(k)) next.delete(k)
      else next.add(k)
      return next
    })
  }

  const remove = async () => {
    if (state.phase !== "done") return
    setWorking(true)
    setConfirm(false)
    setNote("")
    const pairs = [...picked].map((k) => k.split(":").map(Number))
    const r = await api<{ results?: { group: number; idx?: number; ok: boolean; msg: string }[]; error?: string }>("/api/ddelete", { remove: pairs })
    setWorking(false)
    if (r.error || !r.results) {
      setNote(r.error || "Nothing was removed.")
      return
    }
    const ok = new Set(r.results.filter((x) => x.ok && x.idx !== undefined).map((x) => key(x.group, x.idx as number)))
    const failed = r.results.filter((x) => !x.ok).length
    const paths: string[] = []
    let freedNow = 0
    const next = state.groups.map((g) => ({
      ...g,
      files: g.files.map((f, i) => {
        if (!ok.has(key(g.id, i))) return f
        paths.push(f.p)
        freedNow += g.size
        return { ...f, gone: true }
      }),
    }))
    const wasted = next.reduce((s, g) => (live(g) > 1 ? s + g.size * (live(g) - 1) : s), 0)
    setState({ phase: "done", groups: next, wasted })
    setPicked(new Set([...picked].filter((k) => !ok.has(k))))
    onRemoved(paths)
    setNote(`Moved ${ok.size} file${ok.size === 1 ? "" : "s"} to the Recycle Bin and freed ${fmt(freedNow)}.` + (failed ? ` ${failed} could not be moved.` : ""))
  }

  return (
    <section className="rounded-2xl border bg-card p-5">
      <div className="flex items-start gap-4">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-accent text-primary">
          <Copy className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="display text-xl font-bold">Duplicate files</h2>
          <p className="mt-0.5 text-sm text-muted-foreground">Exact copies take up space twice. Nothing is removed until you confirm.</p>
        </div>
        {state.phase === "idle" && (
          <Button variant="secondary" disabled={folders.length === 0} onClick={() => void start()}>
            Look for duplicates
          </Button>
        )}
      </div>

      {state.phase === "idle" && folders.length === 0 && (
        <p className="mt-3 text-sm text-muted-foreground">This works on folders, not on single files.</p>
      )}

      {state.phase === "busy" && (
        <div className="page-in mt-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" />
            {state.text}
          </div>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-muted">
            <div className="h-full rounded-full bg-primary transition-all duration-500" style={{ width: `${Math.max(6, Math.round(state.pct * 100))}%` }} />
          </div>
        </div>
      )}

      {state.phase === "error" && (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <span className="text-sm text-destructive">{state.text}</span>
          <Button variant="outline" size="sm" onClick={() => void start()}>
            Try again
          </Button>
        </div>
      )}

      {state.phase === "done" && groups.length === 0 && (
        <p className="page-in mt-4 flex items-center gap-2 text-sm" aria-live="polite">
          <CheckCircle2 className="size-5" style={{ color: "var(--success)" }} />
          {note || "No exact copies found. Nice and tidy."}
        </p>
      )}

      {state.phase === "done" && groups.length > 0 && (
        <div className="page-in mt-5">
          <div className="flex flex-wrap items-stretch gap-3">
            <div className="min-w-36 rounded-xl bg-muted px-4 py-3">
              <div className="display text-3xl font-extrabold text-primary tabular-nums">{groups.length}</div>
              <div className="text-sm text-muted-foreground">sets of identical files</div>
            </div>
            <div className="min-w-36 rounded-xl bg-muted px-4 py-3">
              <div className="display text-3xl font-extrabold text-primary tabular-nums">{fmt(state.wasted)}</div>
              <div className="text-sm text-muted-foreground">used by extra copies</div>
            </div>
            <div className="flex items-center">
              <Button onClick={() => setOpen(!open)}>{open ? "Hide the list" : "Review and clean up"}</Button>
            </div>
          </div>

          {open && (
            <div className="page-in mt-5">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
                <span>The oldest copy of each file is kept. Untick any copy you want to keep.</span>
                <span className="flex gap-1">
                  <Button variant="ghost" size="sm" onClick={() => setPicked(defaultPicks(state.groups))}>
                    Pick all extras
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => setPicked(new Set())}>
                    Pick none
                  </Button>
                </span>
              </div>

              <ul className="space-y-3">
                {groups.slice(0, shown).map((g) => (
                  <li key={g.id} className="rounded-xl border p-3">
                    <div className="mb-1 px-2 text-sm font-semibold">
                      {live(g)} copies, {fmt(g.size)} each
                    </div>
                    {g.files.map((f, i) => {
                      if (f.gone) return null
                      const on = picked.has(key(g.id, i))
                      return (
                        <label
                          key={f.p}
                          className={cn("flex cursor-pointer items-center gap-3 rounded-lg px-2 py-2 transition-colors hover:bg-muted", on && "bg-muted/60")}
                        >
                          <Checkbox checked={on} onCheckedChange={() => toggle(g, i)} />
                          <div className="min-w-0 flex-1">
                            <div className={cn("truncate text-sm font-medium transition-opacity", on && "line-through opacity-60")}>{baseName(f.p)}</div>
                            <div className="truncate text-xs text-muted-foreground" title={f.p}>
                              {dirName(f.p)}
                            </div>
                          </div>
                          <span className="hidden shrink-0 text-xs text-muted-foreground sm:block">
                            {new Date(f.ns / 1e6).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" })}
                          </span>
                          <span
                            className={cn(
                              "shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium",
                              on ? "bg-destructive/15 text-destructive" : "bg-accent text-primary",
                            )}
                          >
                            {on ? "Remove" : "Keep"}
                          </span>
                        </label>
                      )
                    })}
                  </li>
                ))}
              </ul>

              {groups.length > shown && (
                <div className="mt-3 text-center">
                  <Button variant="ghost" size="sm" onClick={() => setShown(shown + PAGE)}>
                    Show {Math.min(PAGE, groups.length - shown)} more
                  </Button>
                </div>
              )}

              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-muted p-4">
                <div className="text-sm">
                  {selected} file{selected === 1 ? "" : "s"} picked, frees {fmt(freed)}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {confirm ? (
                    <>
                      <span className="text-sm">Move {selected} to the Recycle Bin?</span>
                      <Button variant="outline" size="sm" onClick={() => setConfirm(false)}>
                        Cancel
                      </Button>
                      <Button size="sm" onClick={() => void remove()}>
                        Yes, move them
                      </Button>
                    </>
                  ) : (
                    <Button disabled={selected === 0 || working} onClick={() => setConfirm(true)}>
                      {working ? "Moving..." : "Move to the Recycle Bin"}
                    </Button>
                  )}
                </div>
              </div>
              <p className="mt-2 min-h-5 text-sm text-muted-foreground" aria-live="polite">
                {note}
              </p>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
