import { useEffect, useState } from "react"
import { Images } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Progress } from "@/shared/ui/progress"
import { api, sleep } from "@/shared/lib/api"
import { baseName, dirName, fmt } from "@/shared/lib/format"
import { cn } from "@/shared/lib/utils"

interface SimFile {
  p: string
  size: number
  w: number
  h: number
  gone?: boolean
}
interface SimGroup {
  id: number
  files: SimFile[]
}
interface Status {
  state: string
  done: number
  total: number
  error: string
  groups: SimGroup[]
  ngroups: number
}

const PAGE = 8
const key = (g: number, i: number) => g + ":" + i

function Thumb({ group, idx, name }: { group: number; idx: number; name: string }) {
  const [src, setSrc] = useState("")
  useEffect(() => void api<{ src: string }>("/api/simthumb", { group, idx }).then((r) => setSrc(r.src)), [group, idx])
  return src ? (
    <img src={src} alt={name} className="aspect-video w-full rounded-lg bg-muted object-contain" />
  ) : (
    <div className="aspect-video w-full rounded-lg bg-muted" />
  )
}

// Photos that look nearly the same. Nothing is picked until you pick it.
export function Similar({ onRemoved }: { onRemoved: (paths: string[]) => void }) {
  const [st, setSt] = useState<Status | null>(null)
  const [busy, setBusy] = useState(false)
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [limit, setLimit] = useState(PAGE)
  const [note, setNote] = useState("")

  const start = async () => {
    setBusy(true)
    setPicked(new Set())
    setNote("")
    setLimit(PAGE)
    let r = await api<Status>("/api/similar", { start: true })
    while (r.state === "running") {
      setSt(r)
      await sleep(500)
      r = await api<Status>("/api/similar")
    }
    setSt(r)
    setBusy(false)
  }

  const groups = st?.state === "done" ? st.groups.filter((g) => g.files.filter((f) => !f.gone).length > 1) : []
  const freed = groups.reduce((s, g) => s + g.files.reduce((t, f, i) => t + (picked.has(key(g.id, i)) ? f.size : 0), 0), 0)

  const toggle = (g: SimGroup, i: number) => {
    const k = key(g.id, i)
    if (!picked.has(k) && !g.files.some((f, j) => !f.gone && j !== i && !picked.has(key(g.id, j)))) {
      setNote("One of each set has to stay.")
      return
    }
    setNote("")
    setPicked((prev) => {
      const next = new Set(prev)
      if (next.has(k)) next.delete(k)
      else next.add(k)
      return next
    })
  }

  const allButBest = () => {
    const next = new Set<string>()
    for (const g of groups) g.files.map((f, i) => (f.gone ? -1 : i)).filter((i) => i >= 0).slice(1).forEach((i) => next.add(key(g.id, i)))
    setPicked(next)
    setNote("The first one in each set stays: it has the most detail.")
  }

  const remove = async () => {
    if (!st || !window.confirm(`Move ${picked.size} photo(s) to the Recycle Bin? They look alike, but they are not exact copies.`)) return
    const r = await api<{ results: { group: number; idx?: number; ok: boolean; msg?: string }[] }>("/api/simdelete", {
      remove: [...picked].map((k) => k.split(":").map(Number)),
    })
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
    setNote(`${ok.size} moved to the Recycle Bin.` + (failed ? ` ${failed} kept for safety.` : ""))
  }

  return (
    <section className="rounded-2xl border bg-card p-5">
      <div className="flex items-start gap-4">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-data/15 text-data">
          <Images className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="display text-xl font-bold">Similar photos</h2>
          <p className="mt-0.5 text-sm text-muted-foreground">Bursts and re-saved copies that look nearly the same. You choose what goes.</p>
        </div>
        {!busy && (
          <Button variant="secondary" onClick={() => void start()}>
            {st?.state === "done" ? "Look again" : "Find similar photos"}
          </Button>
        )}
      </div>

      {busy && (
        <div className="mt-4 space-y-2">
          <Progress value={st?.total ? Math.max(3, (st.done / st.total) * 100) : 3} className="h-2.5" />
          <p className="text-sm text-muted-foreground">
            {st?.done.toLocaleString() ?? 0} of {st?.total.toLocaleString() ?? 0} photos looked at
          </p>
          <Button size="sm" className="bg-destructive text-white hover:bg-destructive/90" onClick={() => void api("/api/similar", { cancel: true })}>
            Cancel
          </Button>
        </div>
      )}

      {st?.state === "error" && <p className="mt-3 text-sm text-destructive">{st.error}</p>}
      {st?.state === "done" && groups.length === 0 && <p className="mt-3 text-sm">{note || "No similar photos found."}</p>}

      {groups.length > 0 && (
        <div className="mt-4 space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm text-muted-foreground">
              {groups.length.toLocaleString()} set{groups.length === 1 ? "" : "s"}
            </span>
            <span className="flex-1" />
            <Button variant="outline" size="sm" onClick={allButBest}>
              Select all but the best
            </Button>
            {picked.size > 0 && (
              <Button variant="ghost" size="sm" onClick={() => setPicked(new Set())}>
                Clear
              </Button>
            )}
          </div>
          <ul className="space-y-4">
            {groups.slice(0, limit).map((g) => (
              <li key={g.id} className="grid grid-cols-[repeat(auto-fill,minmax(160px,1fr))] gap-3 rounded-xl border p-3">
                {g.files.map((f, i) => {
                  if (f.gone) return null
                  const on = picked.has(key(g.id, i))
                  return (
                    <label key={f.p} className={cn("cursor-pointer rounded-lg p-2 ring-1", on ? "ring-destructive" : "ring-border")} title={f.p}>
                      <Thumb group={g.id} idx={i} name={baseName(f.p)} />
                      <div className="mt-2 flex items-center gap-2">
                        <input type="checkbox" checked={on} onChange={() => toggle(g, i)} aria-label={"Remove " + baseName(f.p)} className="accent-[var(--primary)]" />
                        <span className="truncate text-sm font-medium">{baseName(f.p)}</span>
                      </div>
                      <div className="truncate text-xs text-muted-foreground">
                        {f.w} x {f.h}, {fmt(f.size)}, {baseName(dirName(f.p))}
                      </div>
                    </label>
                  )
                })}
              </li>
            ))}
          </ul>
          {groups.length > limit && (
            <Button variant="outline" className="w-full" onClick={() => setLimit(limit + PAGE)}>
              Show more sets
            </Button>
          )}
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {note}
          </p>
          {picked.size > 0 && (
            <div className="sticky bottom-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4 shadow-lg">
              <span className="text-sm">
                {picked.size.toLocaleString()} picked, frees {fmt(freed)}
              </span>
              <Button onClick={() => void remove()}>Move to the Recycle Bin</Button>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
