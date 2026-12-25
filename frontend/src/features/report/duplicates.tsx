import { useMemo, useState } from "react"
import { CheckCircle2, Copy, Eye, FileVideo, Image as ImageIcon, Sparkles } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Checkbox } from "@/shared/ui/checkbox"
import { Progress } from "@/shared/ui/progress"
import { api, sleep } from "@/shared/lib/api"
import { baseName, clock, dirName, fmt } from "@/shared/lib/format"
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
interface Prog {
  stage: number
  done: number
  total: number
  bytes: number
  sets: number
  elapsed: number
}
interface DStatus extends Prog {
  state: string
  phase: string
  error: string
  wasted: number
  ngroups: number
  groups: DupGroup[]
}
type State =
  | { phase: "idle" }
  | { phase: "busy"; prog: Prog }
  | { phase: "done"; groups: DupGroup[]; wasted: number; more: number }
  | { phase: "error"; text: string }
type Ask = "" | "bin" | "forever"
type Filter = "all" | "image" | "video"

const STALE = "The Python server is older than this page. Close the dev.bat window, start it again, then retry."
const CANCELLED = "The check was cancelled."
const VIDEO_FILE = /\.(mp4|mov|mkv|avi|wmv|m4v|webm|ts|mts|m2ts|flv)$/i
const STEPS = ["Group by size", "Quick compare", "Confirm large files"]
const PAGE = 25

const key = (group: number, index: number) => group + ":" + index
const live = (g: DupGroup) => g.files.filter((f) => !f.gone).length
const kindOf = (g: DupGroup): "image" | "video" => (VIDEO_FILE.test(g.files[0]?.p ?? "") ? "video" : "image")
const wasteOf = (g: DupGroup) => g.size * Math.max(0, live(g) - 1)

// Compares the files that were already scanned: same size first, then their start and end, then the whole file.
async function scan(say: (p: Prog) => void): Promise<{ groups: DupGroup[]; wasted: number; more: number } | string> {
  const r = await api<{ ok?: boolean; v?: number; error?: string }>("/api/dscan", { fromitems: true })
  if (r.error === "unknown endpoint") return STALE
  if (r.error) return r.error
  if (r.v !== 2) {
    await api("/api/dcancel")
    return STALE
  }
  for (;;) {
    await sleep(500)
    const s = await api<DStatus>("/api/dstatus")
    if (s.state === "done") return { groups: s.groups, wasted: s.wasted, more: Math.max(0, s.ngroups - s.groups.length) }
    if (s.state === "cancelled") return CANCELLED
    if (s.state === "error" || s.error) return s.error || "The check failed."
    say({ stage: s.stage, done: s.done, total: s.total, bytes: s.bytes, sets: s.sets, elapsed: s.elapsed })
  }
}

// Every set keeps one copy. With a folder chosen, the copy in that folder stays; otherwise the oldest does.
// All the other copies are ticked for removal.
function keepPicks(groups: DupGroup[], folder: string): Set<string> {
  const picks = new Set<string>()
  for (const g of groups) {
    const idx = g.files.map((_, i) => i).filter((i) => !g.files[i].gone)
    const inFolder = folder ? idx.filter((i) => dirName(g.files[i].p) === folder) : []
    const stay = inFolder.length ? inFolder[0] : idx[0]
    for (const i of idx) if (i !== stay) picks.add(key(g.id, i))
  }
  return picks
}

function Steps({ stage }: { stage: number }) {
  return (
    <ol className="flex flex-wrap gap-x-6 gap-y-2">
      {STEPS.map((label, i) => {
        const n = i + 1
        const done = n < stage
        const now = n === stage
        return (
          <li key={label} className={cn("flex items-center gap-2 text-sm", now ? "font-medium" : "text-muted-foreground")}>
            <span
              className={cn(
                "grid size-5 place-items-center rounded-full text-xs",
                done || now ? "bg-primary text-primary-foreground" : "bg-muted",
                now && "animate-pulse motion-reduce:animate-none",
              )}
            >
              {done ? "✓" : n}
            </span>
            {label}
          </li>
        )
      })}
    </ol>
  )
}

function Busy({ prog, onCancel }: { prog: Prog; onCancel: () => void }) {
  const pct = prog.total > 0 ? Math.min(100, (prog.done / prog.total) * 100) : 0
  return (
    <div className="page-in mt-5 rounded-xl bg-muted p-5">
      <Steps stage={prog.stage} />
      <div className="mt-4 flex flex-wrap items-baseline gap-x-2">
        {prog.total > 0 ? (
          <>
            <span className="display text-3xl font-extrabold tabular-nums">{prog.done.toLocaleString()}</span>
            <span className="text-muted-foreground">of {prog.total.toLocaleString()} files checked</span>
          </>
        ) : (
          <span className="text-muted-foreground">Looking at file sizes...</span>
        )}
      </div>
      <Progress value={prog.total > 0 ? Math.max(3, pct) : 100} className={cn("mt-3 h-2.5", prog.total === 0 && "animate-pulse motion-reduce:animate-none")} />
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        <span>{fmt(prog.bytes)} read</span>
        {prog.sets > 0 && <span>{prog.sets.toLocaleString()} possible sets</span>}
        <span className="text-muted-foreground">{clock(prog.elapsed)}</span>
      </div>
      <Button size="sm" className="mt-4 bg-destructive text-white hover:bg-destructive/90" onClick={onCancel}>
        Cancel
      </Button>
    </div>
  )
}

// The bar with the buttons. It floats at the bottom of the list, so you never have to scroll to find it.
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
    <div className="sticky bottom-4 z-10 flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4 shadow-lg ring-1 ring-primary/30">
      <div className="text-sm" aria-live="polite">
        <span className="font-semibold">
          {selected.toLocaleString()} file{selected === 1 ? "" : "s"}
        </span>{" "}
        picked, frees <span className="font-semibold">{fmt(freed)}</span>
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
              {ask === "bin" ? `Move ${selected.toLocaleString()} to the Recycle Bin?` : `Delete ${selected.toLocaleString()} for good? This cannot be undone.`}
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

function SetCard({
  g,
  share,
  picked,
  onToggle,
  onView,
}: {
  g: DupGroup
  share: number
  picked: Set<string>
  onToggle: (g: DupGroup, i: number) => void
  onView: (group: number, idx: number) => void
}) {
  const first = g.files.findIndex((f) => !f.gone)
  const Icon = kindOf(g) === "video" ? FileVideo : ImageIcon
  return (
    <li className="rounded-xl border p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
            <Icon className="size-5" />
          </span>
          <div className="min-w-0">
            <div className="truncate font-medium">{baseName(g.files[first]?.p ?? "")}</div>
            <div className="text-sm text-muted-foreground">
              {live(g)} copies, {fmt(g.size)} each
            </div>
          </div>
        </div>
        <div className="text-right">
          <div className="font-medium tabular-nums">{fmt(wasteOf(g))} wasted</div>
          <div className="text-sm text-muted-foreground">{share < 0.1 ? "under 0.1%" : share.toFixed(1) + "%"} of all extra space</div>
        </div>
      </div>
      <Progress value={Math.max(2, share)} className="mt-3 h-1.5" />
      <ul className="mt-2">
        {g.files.map((f, i) => {
          if (f.gone) return null
          const on = picked.has(key(g.id, i))
          return (
            <li key={f.p}>
              <label className={cn("flex cursor-pointer items-center gap-3 rounded-lg border-t px-2 py-2.5 transition-colors hover:bg-muted", on && "bg-muted/60")}>
                <Checkbox checked={on} onCheckedChange={() => onToggle(g, i)} aria-label={(on ? "Keep " : "Remove ") + f.p} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className={cn("truncate text-sm font-medium transition-opacity", on && "line-through opacity-60")}>{baseName(f.p)}</span>
                    {i === first && <span className="shrink-0 rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">Oldest</span>}
                  </div>
                  <div className="truncate text-xs text-muted-foreground" title={f.p}>
                    {dirName(f.p)} &middot; {new Date(f.ns / 1e6).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" })}
                  </div>
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-8 shrink-0 gap-1.5 px-2"
                  title="Open this file"
                  onClick={(e) => {
                    e.preventDefault()
                    e.stopPropagation()
                    onView(g.id, i)
                  }}
                >
                  <Eye className="size-4" />
                  View
                </Button>
                <span className={cn("w-16 shrink-0 rounded-full px-2.5 py-0.5 text-center text-xs font-medium", on ? "bg-destructive/15 text-destructive" : "bg-accent text-primary")}>
                  {on ? "Remove" : "Keep"}
                </span>
              </label>
            </li>
          )
        })}
      </ul>
    </li>
  )
}

export function Duplicates({ totalBytes, onRemoved }: { totalBytes: number; onRemoved: (paths: string[]) => void }) {
  const [state, setState] = useState<State>({ phase: "idle" })
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [ask, setAsk] = useState<Ask>("")
  const [working, setWorking] = useState(false)
  const [note, setNote] = useState("")
  const [filter, setFilter] = useState<Filter>("all")
  const [keepIn, setKeepIn] = useState("")
  const [limit, setLimit] = useState(PAGE)

  const start = async () => {
    setNote("")
    setAsk("")
    setKeepIn("")
    setFilter("all")
    setLimit(PAGE)
    setState({ phase: "busy", prog: { stage: 1, done: 0, total: 0, bytes: 0, sets: 0, elapsed: 0 } })
    const r = await scan((prog) => setState({ phase: "busy", prog }))
    if (r === CANCELLED) {
      setState({ phase: "idle" })
      setNote("Check cancelled.")
      return
    }
    if (typeof r === "string") {
      setState({ phase: "error", text: r })
      return
    }
    setPicked(new Set())
    setState({ phase: "done", groups: r.groups, wasted: r.wasted, more: r.more })
  }

  const groups = useMemo(() => (state.phase === "done" ? state.groups.filter((g) => live(g) > 1) : []), [state])
  const counts = useMemo(() => {
    const c = { all: groups.length, image: 0, video: 0 }
    for (const g of groups) c[kindOf(g)] += 1
    return c
  }, [groups])
  // The folders that hold copies in the most sets: good candidates for "keep the copies in this one".
  const folderChoices = useMemo(() => {
    const n = new Map<string, number>()
    for (const g of groups) for (const d of new Set(g.files.filter((f) => !f.gone).map((f) => dirName(f.p)))) n.set(d, (n.get(d) ?? 0) + 1)
    return [...n.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10)
  }, [groups])

  const apply = (folder: string) => {
    if (state.phase !== "done") return
    const next = keepPicks(groups, folder)
    setPicked(next)
    setAsk("")
    setNote(
      next.size
        ? `Picked ${next.size.toLocaleString()} extra cop${next.size === 1 ? "y" : "ies"}. ${folder ? `Copies in ${baseName(folder)} stay.` : "The oldest of every file stays."}`
        : "Nothing to pick.",
    )
  }

  const clearSelect = () => {
    setPicked(new Set())
    setAsk("")
    setNote("")
  }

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

  const visible = groups.filter((g) => filter === "all" || kindOf(g) === filter)
  const wasted = state.phase === "done" ? state.wasted : 0
  const extra = groups.reduce((s, g) => s + live(g) - 1, 0)
  const share = totalBytes > 0 ? Math.min(100, (wasted / totalBytes) * 100) : 0
  const pills: [Filter, string][] = [
    ["all", "All"],
    ["image", "Photos"],
    ["video", "Videos"],
  ]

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
          <Button variant="secondary" onClick={() => void start()}>
            Look for duplicates
          </Button>
        )}
      </div>

      {state.phase === "idle" && note && <p className="mt-3 text-sm text-muted-foreground">{note}</p>}

      {state.phase === "busy" && <Busy prog={state.prog} onCancel={() => void api("/api/dcancel")} />}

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
          <div className="rounded-xl bg-muted p-5">
            <div className="flex flex-wrap items-baseline gap-x-3">
              <span className="display text-4xl font-extrabold text-primary tabular-nums">{fmt(wasted)}</span>
              <span className="text-muted-foreground">
                are extra copies{totalBytes > 0 && `, ${share < 1 ? "under 1%" : Math.round(share) + "%"} of the ${fmt(totalBytes)} you scanned`}
              </span>
            </div>
            <div className="relative mt-3 h-2.5 overflow-hidden rounded-full bg-[repeating-linear-gradient(135deg,var(--muted)_0_8px,transparent_8px_16px)] ring-1 ring-border">
              <div className="absolute inset-y-0 left-0 rounded-full bg-primary" style={{ width: Math.max(1.5, share) + "%" }} />
            </div>
            <div className="mt-2 text-sm text-muted-foreground">
              {groups.length.toLocaleString()} sets of identical files, {extra.toLocaleString()} extra cop{extra === 1 ? "y" : "ies"}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {pills.map(([f, label]) => (
              <button
                key={f}
                type="button"
                aria-pressed={filter === f}
                onClick={() => {
                  setFilter(f)
                  setLimit(PAGE)
                }}
                className={cn(
                  "rounded-full border px-3.5 py-1 text-sm transition-colors",
                  filter === f ? "border-primary bg-primary text-primary-foreground" : "hover:bg-muted",
                )}
              >
                {label} ({counts[f].toLocaleString()})
              </button>
            ))}
            <span className="flex-1" />
            <label className="flex items-center gap-2 text-sm text-muted-foreground">
              Keep copies in
              <select
                value={keepIn}
                onChange={(e) => {
                  setKeepIn(e.target.value)
                  apply(e.target.value)
                }}
                className="h-9 max-w-48 rounded-lg border bg-background px-2 text-sm text-foreground"
              >
                <option value="">the oldest</option>
                {folderChoices.map(([d, n]) => (
                  <option key={d} value={d}>
                    {baseName(d)} ({n.toLocaleString()} sets)
                  </option>
                ))}
              </select>
            </label>
            <Button variant="outline" onClick={() => apply(keepIn)}>
              <Sparkles className="size-4" /> Smart select
            </Button>
            {picked.size > 0 && (
              <Button variant="ghost" size="sm" onClick={clearSelect}>
                Clear
              </Button>
            )}
          </div>
          <p className="-mt-2 text-xs text-muted-foreground">Smart select ticks every extra copy. A set with no copy in the chosen folder keeps its oldest.</p>

          <p className="min-h-5 text-sm text-muted-foreground" aria-live="polite">
            {note}
          </p>

          <ul className="space-y-3">
            {visible.slice(0, limit).map((g) => (
              <SetCard key={g.id} g={g} share={wasted > 0 ? (wasteOf(g) / wasted) * 100 : 0} picked={picked} onToggle={toggle} onView={(a, b) => void view(a, b)} />
            ))}
          </ul>
          {visible.length > limit && (
            <Button variant="outline" className="w-full" onClick={() => setLimit(limit + PAGE)}>
              Show {Math.min(PAGE, visible.length - limit)} more of {(visible.length - limit).toLocaleString()} sets
            </Button>
          )}
          {state.more > 0 && (
            <p className="text-xs text-muted-foreground">Showing the {state.groups.length} biggest sets. Run it again after cleaning to see the rest.</p>
          )}

          <ActionBar
            selected={selected}
            freed={freed}
            ask={ask}
            working={working}
            onAsk={setAsk}
            onCancel={() => setAsk("")}
            onGo={() => void remove()}
          />
        </div>
      )}
    </section>
  )
}
