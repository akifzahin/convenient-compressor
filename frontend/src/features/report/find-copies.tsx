import { useEffect, useMemo, useState } from "react"
import { Copy, Play, Sparkles } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Progress } from "@/shared/ui/progress"
import { api, sleep, type Kind } from "@/shared/lib/api"
import { baseName, clock, dirName, fmt } from "@/shared/lib/format"
import { view } from "@/shared/lib/store"
import { cn } from "@/shared/lib/utils"

interface CopyFile {
  id: number
  p: string
  size: number
  kind: Kind
  w?: number
  h?: number
  gone?: boolean
}
interface CopySet {
  id: number
  type: "exact" | "alike"
  files: CopyFile[]
}
interface Status {
  state: string
  stage: number
  done: number
  total: number
  bytes: number
  elapsed: number
  error?: string
  groups: CopySet[]
  ngroups: number
}
type Filter = "all" | "image" | "video"
type Ask = "" | "bin" | "forever"

const PAGE = 10
const STEPS: Record<number, string> = { 1: "Looking for exact copies", 2: "Looking for photos that look alike" }
const key = (set: number, index: number) => set + ":" + index
const live = (g: CopySet) => g.files.filter((f) => !f.gone)

function Thumb({ file }: { file: CopyFile }) {
  const [src, setSrc] = useState("")
  useEffect(() => void api<{ src?: string }>("/api/thumb", { id: file.id }).then((r) => setSrc(r.src ?? "")), [file.id])
  return (
    <button
      type="button"
      title={"Open " + baseName(file.p)}
      onClick={() => view(file.id)}
      className="relative block aspect-video w-full overflow-hidden rounded-lg bg-muted"
    >
      {src && <img src={src} alt={baseName(file.p)} className="size-full object-contain" />}
      {file.kind === "video" && <Play className="absolute inset-0 m-auto size-9 rounded-full bg-black/55 p-2 text-white" />}
    </button>
  )
}

// Which files to tick: everything in each set except one. With a folder chosen, the one in that folder stays.
// Otherwise the first stays: the most detail for look-alikes, the oldest for exact copies.
function extras(sets: CopySet[], folder: string): Set<string> {
  const picks = new Set<string>()
  for (const g of sets) {
    const idx = g.files.map((f, i) => (f.gone ? -1 : i)).filter((i) => i >= 0)
    const stay = idx.find((i) => folder && dirName(g.files[i].p) === folder) ?? idx[0]
    for (const i of idx) if (i !== stay) picks.add(key(g.id, i))
  }
  return picks
}

// Exact copies and photos that look alike, in one gallery. Nothing is removed until you confirm.
export function FindCopies({ onRemoved }: { onRemoved: (paths: string[]) => void }) {
  const [st, setSt] = useState<Status | null>(null)
  const [busy, setBusy] = useState(false)
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [ask, setAsk] = useState<Ask>("")
  const [limit, setLimit] = useState(PAGE)
  const [filter, setFilter] = useState<Filter>("all")
  const [keepIn, setKeepIn] = useState("")
  const [note, setNote] = useState("")

  const start = async () => {
    setBusy(true)
    setPicked(new Set())
    setAsk("")
    setNote("")
    setKeepIn("")
    setFilter("all")
    setLimit(PAGE)
    let r = await api<Status>("/api/copies", { start: true })
    while (r.state === "running") {
      setSt(r)
      await sleep(500)
      r = await api<Status>("/api/copies")
    }
    if (r.state === "cancelled") setNote("Search cancelled.")
    setSt(r)
    setBusy(false)
  }

  const sets = useMemo(() => (st?.state === "done" ? st.groups.filter((g) => live(g).length > 1) : []), [st])
  const visible = sets.filter((g) => filter === "all" || g.files[0].kind === filter)
  const folders = useMemo(() => {
    const n = new Map<string, number>()
    for (const g of sets) for (const d of new Set(live(g).map((f) => dirName(f.p)))) n.set(d, (n.get(d) ?? 0) + 1)
    return [...n.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10)
  }, [sets])

  let freed = 0
  let spare = 0
  for (const g of sets) {
    g.files.forEach((f, i) => {
      if (picked.has(key(g.id, i))) freed += f.size
    })
    spare += live(g)
      .slice(1)
      .reduce((s, f) => s + f.size, 0)
  }

  const toggle = (g: CopySet, i: number) => {
    const k = key(g.id, i)
    if (!picked.has(k) && !g.files.some((f, j) => !f.gone && j !== i && !picked.has(key(g.id, j)))) {
      setNote("One of each set has to stay.")
      return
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

  const selectExtras = (folder: string) => {
    setAsk("")
    setPicked(extras(visible, folder))
    setNote(folder ? `Copies in ${baseName(folder)} stay where a set has one.` : "The first one in each set stays.")
  }

  const remove = async () => {
    if (!st) return
    const forever = ask === "forever"
    setAsk("")
    const r = await api<{ results?: { group: number; idx?: number; ok: boolean }[]; error?: string }>("/api/copiesdelete", {
      remove: [...picked].map((k) => k.split(":").map(Number)),
      permanent: forever,
    })
    if (!r.results) {
      setNote(r.error || "Nothing was removed.")
      return
    }
    const ok = new Set(r.results.filter((x) => x.ok).map((x) => key(x.group, x.idx as number)))
    const paths: string[] = []
    setSt({
      ...st,
      groups: st.groups.map((g) => ({
        ...g,
        files: g.files.map((f, i) => {
          if (!ok.has(key(g.id, i))) return f
          paths.push(f.p)
          return { ...f, gone: true }
        }),
      })),
    })
    setPicked(new Set())
    onRemoved(paths)
    const failed = r.results.filter((x) => !x.ok).length
    setNote(`${ok.size} ${forever ? "deleted" : "moved to the Recycle Bin"}.` + (failed ? ` ${failed} kept for safety.` : ""))
  }

  return (
    <section className="rounded-2xl border bg-card p-5">
      <div className="flex items-start gap-4">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-data/15 text-data">
          <Copy className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="display text-xl font-bold">Find copies</h2>
          <p className="mt-0.5 text-sm text-muted-foreground">Exact duplicates and photos that look alike. You choose what goes.</p>
        </div>
        {!busy && (
          <Button variant="secondary" onClick={() => void start()}>
            {st?.state === "done" ? "Look again" : "Find copies"}
          </Button>
        )}
      </div>

      {busy && (
        <div className="mt-4 space-y-2">
          <p className="font-semibold">{STEPS[st?.stage ?? 1] ?? STEPS[1]}</p>
          <Progress value={st?.total ? Math.max(3, (st.done / st.total) * 100) : null} className="h-2.5" />
          <p className="text-sm text-muted-foreground">
            {st?.total ? `${st.done.toLocaleString()} of ${st.total.toLocaleString()} files` : "Looking at file sizes"}
            {st ? `, ${clock(st.elapsed)}` : ""}
          </p>
          <Button size="sm" className="bg-destructive text-white hover:bg-destructive/90" onClick={() => void api("/api/copies", { cancel: true })}>
            Cancel
          </Button>
        </div>
      )}

      {st?.state === "error" && <p className="mt-3 text-sm text-destructive">{st.error}</p>}
      {st?.state === "done" && sets.length === 0 && <p className="mt-3 text-sm">{note || "No copies found. Nice and tidy."}</p>}
      {!busy && st?.state === "cancelled" && <p className="mt-3 text-sm text-muted-foreground">{note}</p>}

      {sets.length > 0 && (
        <div className="mt-4 space-y-4">
          <p>
            <span className="display text-3xl font-extrabold text-data tabular-nums">{fmt(spare)}</span>{" "}
            <span className="text-muted-foreground">
              in extra copies, {sets.length.toLocaleString()} set{sets.length === 1 ? "" : "s"}
            </span>
          </p>
          <div className="flex flex-wrap items-center gap-2">
            {(
              [
                ["all", "All"],
                ["image", "Photos"],
                ["video", "Videos"],
              ] as const
            ).map(([f, label]) => (
              <button
                key={f}
                type="button"
                aria-pressed={filter === f}
                onClick={() => {
                  setFilter(f)
                  setLimit(PAGE)
                }}
                className={cn("rounded-full border px-3 py-1 text-sm", filter === f ? "border-primary bg-primary text-primary-foreground" : "hover:bg-muted")}
              >
                {label}
              </button>
            ))}
            <span className="flex-1" />
            <label className="flex items-center gap-2 text-sm text-muted-foreground">
              Keep
              <select
                value={keepIn}
                onChange={(e) => {
                  setKeepIn(e.target.value)
                  selectExtras(e.target.value)
                }}
                className="h-9 max-w-48 rounded-lg border bg-background px-2 text-sm text-foreground"
              >
                <option value="">the best or oldest</option>
                {folders.map(([d, n]) => (
                  <option key={d} value={d}>
                    copies in {baseName(d)} ({n.toLocaleString()} sets)
                  </option>
                ))}
              </select>
            </label>
            <Button variant="outline" size="sm" onClick={() => selectExtras(keepIn)}>
              <Sparkles className="size-4" /> Select all but the best
            </Button>
            {picked.size > 0 && (
              <Button variant="ghost" size="sm" onClick={() => setPicked(new Set())}>
                Clear
              </Button>
            )}
          </div>
          <p className="min-h-5 text-sm text-muted-foreground" aria-live="polite">
            {note}
          </p>

          <ul className="space-y-4">
            {visible.slice(0, limit).map((g) => (
              <li key={g.id} className="rounded-xl border p-3">
                <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
                  <span className={cn("rounded-full px-2.5 py-0.5 font-medium", g.type === "exact" ? "bg-data/15 text-data" : "bg-primary/10 text-primary")}>
                    {g.type === "exact" ? "Exact copy" : "Looks alike"}
                  </span>
                  <span className="text-muted-foreground">{live(g).length} files</span>
                </div>
                <div className="grid grid-cols-[repeat(auto-fill,minmax(160px,1fr))] gap-3">
                  {g.files.map((f, i) => {
                    if (f.gone) return null
                    const on = picked.has(key(g.id, i))
                    return (
                      <div key={f.p} className={cn("rounded-lg p-2 ring-1", on ? "ring-destructive" : "ring-border")} title={f.p}>
                        <Thumb file={f} />
                        <label className="mt-2 flex cursor-pointer items-center gap-2">
                          <input type="checkbox" checked={on} onChange={() => toggle(g, i)} aria-label={"Remove " + baseName(f.p)} className="accent-[var(--primary)]" />
                          <span className="truncate text-sm font-medium">{baseName(f.p)}</span>
                        </label>
                        <div className="truncate text-xs text-muted-foreground">
                          {f.w && g.type === "alike" ? `${f.w} x ${f.h}, ` : ""}
                          {fmt(f.size)}, {baseName(dirName(f.p))}
                        </div>
                      </div>
                    )
                  })}
                </div>
              </li>
            ))}
          </ul>
          {visible.length > limit && (
            <Button variant="outline" className="w-full" onClick={() => setLimit(limit + PAGE)}>
              Show more sets ({(visible.length - limit).toLocaleString()} left)
            </Button>
          )}
          {st && st.ngroups > st.groups.length && (
            <p className="text-xs text-muted-foreground">Showing the {st.groups.length} biggest sets. Look again after cleaning to see the rest.</p>
          )}

          {picked.size > 0 && (
            <div className="sticky bottom-4 z-10 flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4 shadow-lg">
              <span className="text-sm">
                {picked.size.toLocaleString()} picked, frees {fmt(freed)}
              </span>
              {ask === "" ? (
                <div className="flex gap-2">
                  <Button variant="outline" onClick={() => setAsk("forever")}>
                    Delete permanently
                  </Button>
                  <Button onClick={() => setAsk("bin")}>Move to the Recycle Bin</Button>
                </div>
              ) : (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm">
                    {ask === "bin" ? `Move ${picked.size} to the Recycle Bin?` : `Delete ${picked.size} for good? This cannot be undone.`}
                  </span>
                  <Button variant="outline" size="sm" onClick={() => setAsk("")}>
                    Cancel
                  </Button>
                  <Button size="sm" className={cn(ask === "forever" && "bg-destructive text-white hover:bg-destructive/90")} onClick={() => void remove()}>
                    {ask === "bin" ? "Yes, move them" : "Yes, delete them"}
                  </Button>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
