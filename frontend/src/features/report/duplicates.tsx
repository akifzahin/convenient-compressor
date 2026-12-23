import { useState } from "react"
import { CheckCircle2, Copy, Eye, Loader2 } from "lucide-react"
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
  | { phase: "done"; groups: DupGroup[]; wasted: number; more: number }
  | { phase: "error"; text: string }
type Keep = "oldest" | "newest"
type Ask = "" | "bin" | "forever"

const key = (group: number, index: number) => group + ":" + index
const live = (g: DupGroup) => g.files.filter((f) => !f.gone).length

// Lists the folders, then compares files that have the same size. Gives back the groups, or a message when it fails.
async function scan(
  folders: string[],
  recursive: boolean,
  say: (text: string, pct: number) => void,
): Promise<{ groups: DupGroup[]; wasted: number; more: number } | string> {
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
    const s = await api<{ state: string; phase: string; error: string; done: number; total: number; wasted: number; ngroups: number; groups: DupGroup[] }>("/api/dstatus")
    if (s.state === "done") return { groups: s.groups, wasted: s.wasted, more: Math.max(0, s.ngroups - s.groups.length) }
    if (s.state === "cancelled") return "The check was cancelled."
    if (s.state === "error" || s.error) return s.error || "The check failed."
    say(s.phase || "Comparing...", s.total ? s.done / s.total : 0)
  }
}

// Every set keeps one copy (the oldest or the newest); all the others are ticked for removal.
function defaultPicks(groups: DupGroup[], keep: Keep): Set<string> {
  const picks = new Set<string>()
  for (const g of groups) {
    const idx = g.files.map((_, i) => i).filter((i) => !g.files[i].gone)
    const stay = keep === "oldest" ? idx[0] : idx[idx.length - 1]
    for (const i of idx) if (i !== stay) picks.add(key(g.id, i))
  }
  return picks
}

// The bar with the buttons. It is shown above and below the list, so you never have to scroll to find it.
function ActionBar({
  selected,
  freed,
  ask,
  working,
  onAsk,
  onCancel,
  onGo,
}: {
  selected: number
  freed: number
  ask: Ask
  working: boolean
  onAsk: (a: Ask) => void
  onCancel: () => void
  onGo: () => void
}) {
  const none = selected === 0 || working
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-muted p-4">
      <div className="text-sm">
        <span className="font-semibold">
          {selected} file{selected === 1 ? "" : "s"}
        </span>{" "}
        picked, frees {fmt(freed)}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {ask === "" ? (
          <>
            <Button variant="outline" disabled={none} onClick={() => onAsk("forever")}>
              Delete permanently
            </Button>
            <Button disabled={none} onClick={() => onAsk("bin")}>
              {working ? "Working..." : "Move to the Recycle Bin"}
            </Button>
          </>
        ) : (
          <>
            <span className="text-sm">
              {ask === "bin" ? `Move ${selected} to the Recycle Bin?` : `Delete ${selected} for good? This cannot be undone.`}
            </span>
            <Button variant="outline" size="sm" onClick={onCancel}>
              Cancel
            </Button>
            <Button size="sm" className={cn(ask === "forever" && "bg-destructive text-white hover:bg-destructive/90")} onClick={onGo}>
              {ask === "bin" ? "Yes, move them" : "Yes, delete them"}
            </Button>
          </>
        )}
      </div>
    </div>
  )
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
  const [keep, setKeep] = useState<Keep>("oldest")
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [ask, setAsk] = useState<Ask>("")
  const [working, setWorking] = useState(false)
  const [note, setNote] = useState("")

  const start = async () => {
    setNote("")
    setOpen(false)
    setAsk("")
    setState({ phase: "busy", text: "Listing files...", pct: 0 })
    const r = await scan(folders, recursive, (text, pct) => setState({ phase: "busy", text, pct }))
    if (typeof r === "string") {
      setState({ phase: "error", text: r })
      return
    }
    setPicked(defaultPicks(r.groups, keep))
    setState({ phase: "done", groups: r.groups, wasted: r.wasted, more: r.more })
  }

  const chooseKeep = (k: Keep) => {
    if (state.phase !== "done") return
    setKeep(k)
    setPicked(defaultPicks(state.groups, k))
    setAsk("")
    setNote("")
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
    setAsk("")
    setPicked((prev) => {
      const next = new Set(prev)
      if (next.has(k)) next.delete(k)
      else next.add(k)
      return next
    })
  }

  const remove = async () => {
    if (state.phase !== "done") return
    const forever = ask === "forever"
    setWorking(true)
    setAsk("")
    setNote("")
    const pairs = [...picked].map((k) => k.split(":").map(Number))
    const r = await api<{ results?: { group: number; idx?: number; ok: boolean; msg: string }[]; error?: string }>("/api/ddelete", {
      remove: pairs,
      permanent: forever,
    })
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
    setState({ phase: "done", groups: next, wasted, more: state.more })
    setPicked(new Set([...picked].filter((k) => !ok.has(k))))
    onRemoved(paths)
    setNote(
      `${forever ? "Permanently deleted" : "Moved to the Recycle Bin:"} ${ok.size} file${ok.size === 1 ? "" : "s"}, freed ${fmt(freedNow)}.` +
        (failed ? ` ${failed} could not be removed.` : ""),
    )
  }

  // Opens the file in your usual app (photo viewer, video player) so you can see which copy is which.
  const view = async (group: number, idx: number) => {
    const r = await api<{ error?: string }>("/api/dopen", { group, idx })
    if (r.error) setNote("Could not open it: " + r.error)
  }

  const bar = (
    <ActionBar
      selected={selected}
      freed={freed}
      ask={ask}
      working={working}
      onAsk={setAsk}
      onCancel={() => setAsk("")}
      onGo={() => void remove()}
    />
  )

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
        <div className="page-in mt-5 space-y-4">
          <div className="flex flex-wrap gap-3">
            <div className="min-w-36 rounded-xl bg-muted px-4 py-3">
              <div className="display text-3xl font-extrabold text-primary tabular-nums">{groups.length}</div>
              <div className="text-sm text-muted-foreground">sets of identical files</div>
            </div>
            <div className="min-w-36 rounded-xl bg-muted px-4 py-3">
              <div className="display text-3xl font-extrabold text-primary tabular-nums">{fmt(state.wasted)}</div>
              <div className="text-sm text-muted-foreground">used by extra copies</div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-semibold">Smart select</span>
            {(["oldest", "newest"] as Keep[]).map((k) => (
              <button
                key={k}
                type="button"
                aria-pressed={keep === k}
                onClick={() => chooseKeep(k)}
                className={cn(
                  "rounded-full border px-3.5 py-1 font-medium transition-colors",
                  keep === k ? "border-primary bg-primary text-primary-foreground" : "hover:bg-muted",
                )}
              >
                Keep the {k}
              </button>
            ))}
          </div>

          {bar}
          <p className="min-h-5 text-sm text-muted-foreground" aria-live="polite">
            {note}
          </p>

          <Button variant="ghost" className="-mt-2 px-2" onClick={() => setOpen(!open)}>
            {open ? "Hide the list" : `Check the list first (${groups.length} sets)`}
          </Button>

          {open && (
            <div className="page-in space-y-4">
              <ul className="max-h-96 divide-y overflow-y-auto rounded-xl border px-3">
                {groups.map((g) => (
                  <li key={g.id} className="py-2">
                    <div className="px-2 text-sm font-semibold">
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
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-8 shrink-0 gap-1.5 px-2"
                            title="Open this file"
                            onClick={(e) => {
                              e.preventDefault()
                              e.stopPropagation()
                              void view(g.id, i)
                            }}
                          >
                            <Eye className="size-4" />
                            View
                          </Button>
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
              {state.more > 0 && (
                <p className="text-xs text-muted-foreground">Showing the {state.groups.length} biggest sets. Run it again after cleaning to see the rest.</p>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
