import { useMemo, useState } from "react"
import { Loader2 } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { BackButton } from "@/shared/components/back-button"
import { ContinueButton } from "@/shared/components/continue-button"
import { toRow, type Row } from "@/features/report/rows"
import { TypeSplit } from "@/features/report/type-split"
import { SpaceMap } from "@/features/report/space-map"
import { BigFiles } from "@/features/report/big-files"
import { TimelineGrid } from "@/features/report/timeline-grid"
import { Hero } from "@/shared/components/hero"
import { api, sleep, type Item } from "@/shared/lib/api"
import { baseName, dirName, fmt } from "@/shared/lib/format"
import { useApp } from "@/shared/lib/store"

const MB = 1024 * 1024

interface Group {
  key: string
  title: string
  hint: string
  items: Item[]
}

const sum = (a: Item[]) => a.reduce((s, i) => s + i.size, 0)

function buildRows(list: Item[]) {
  const photos = list.filter((i) => i.kind === "image")
  const videos = list.filter((i) => i.kind === "video")
  const type: Row[] = []
  if (photos.length) type.push(toRow("Photos", sum(photos), photos.length))
  if (videos.length) type.push(toRow("Videos", sum(videos), videos.length))

  const byDir = new Map<string, Item[]>()
  for (const i of list) {
    const d = dirName(i.path)
    byDir.set(d, [...(byDir.get(d) ?? []), i])
  }
  const dirs = [...byDir.entries()].sort((a, b) => sum(b[1]) - sum(a[1]))
  const folder: Row[] = dirs.slice(0, 6).map(([d, v]) => toRow(baseName(d), sum(v), v.length))
  const rest = dirs.slice(6).flatMap(([, v]) => v)
  if (rest.length) folder.push(toRow(`${dirs.length - 6} other folders`, sum(rest), rest.length))

  const byYear = new Map<string, Item[]>()
  for (const i of list) {
    if (!i.mtime) continue
    const y = String(new Date(i.mtime * 1000).getFullYear())
    byYear.set(y, [...(byYear.get(y) ?? []), i])
  }
  const year: Row[] = [...byYear.entries()].sort((a, b) => a[0].localeCompare(b[0])).slice(-8).map(([y, v]) => toRow(y, sum(v), v.length))
  return { type, folder, year }
}

function buildGroups(list: Item[]): Group[] {
  const yearAgo = Date.now() / 1000 - 365 * 86400
  const defs: Group[] = [
    { key: "bigvid", title: "Videos over 500 MB", hint: "Usually the biggest win", items: list.filter((i) => i.kind === "video" && i.size > 500 * MB) },
    { key: "bigpic", title: "Photos over 5 MB", hint: "Large screenshots and camera photos", items: list.filter((i) => i.kind === "image" && i.size > 5 * MB) },
    { key: "old", title: "Older than a year", hint: "Safe to shrink, rarely opened", items: list.filter((i) => !!i.mtime && i.mtime < yearAgo) },
  ]
  return defs.filter((g) => g.items.length > 0 && g.items.length < list.length)
}

type DupState = { phase: "idle" } | { phase: "busy"; text: string } | { phase: "done"; groups: number; wasted: number } | { phase: "error"; text: string }

export function Report() {
  const { allItems, items, scope, folders, recursive, patch } = useApp()
  const all = useMemo(() => Object.values(allItems), [allItems])
  const rows = useMemo(() => buildRows(all), [all])
  const groups = useMemo(() => buildGroups(all), [all])
  const [dup, setDup] = useState<DupState>({ phase: "idle" })
  const total = sum(all)

  const only = (g: Group) => {
    const subset: Record<number, Item> = {}
    for (const i of g.items) subset[i.id] = i
    patch({ items: subset, scope: g.title })
  }

  const findDuplicates = async () => {
    setDup({ phase: "busy", text: "Listing files..." })
    const r = await api<{ error?: string }>("/api/rscan", { folders, recursive, outdir: "" })
    if (r.error) {
      setDup({ phase: "error", text: r.error })
      return
    }
    for (;;) {
      await sleep(700)
      const s = await api<{ state: string; phase: string; error: string }>("/api/rstatus")
      if (s.state === "done") break
      if (s.state === "error" || s.error) {
        setDup({ phase: "error", text: s.error || "The scan failed." })
        return
      }
      setDup({ phase: "busy", text: s.phase || "Looking..." })
    }
    const d = await api<{ error?: string }>("/api/dscan")
    if (d.error) {
      setDup({ phase: "error", text: d.error })
      return
    }
    for (;;) {
      await sleep(800)
      const s = await api<{ state: string; phase: string; error: string; ngroups: number; wasted: number }>("/api/dstatus")
      if (s.state === "done") {
        setDup({ phase: "done", groups: s.ngroups, wasted: s.wasted })
        return
      }
      if (s.state === "error" || s.error) {
        setDup({ phase: "error", text: s.error || "The check failed." })
        return
      }
      setDup({ phase: "busy", text: s.phase || "Comparing..." })
    }
  }

  const classicUrl = import.meta.env.DEV ? "http://127.0.0.1:8765/classic" : "/classic"
  const count = Object.keys(items).length

  return (
    <div>
      <h1 className="display text-4xl font-extrabold tracking-tight sm:text-5xl">Here's what we found</h1>
      <div className="mt-6">
        <Hero bytes={total} label={`across ${all.length} file${all.length === 1 ? "" : "s"}`} />
      </div>

      <div className="mt-8">
        <TypeSplit rows={rows.type} />
      </div>

      <div className="mt-10 space-y-5">
        <SpaceMap rows={rows.folder} items={all} />
        <div className="grid gap-5 md:grid-cols-2">
          <BigFiles items={all} />
          <TimelineGrid items={all} />
        </div>
      </div>

      {groups.length > 0 && (
        <section className="mt-10 space-y-3">
          <h2 className="display text-xl font-bold">Start with the big ones?</h2>
          <div className="grid gap-3 sm:grid-cols-3">
            {groups.map((g) => (
              <div key={g.key} className="flex flex-col justify-between rounded-xl border bg-card p-4">
                <div>
                  <div className="font-semibold">{g.title}</div>
                  <div className="text-sm text-muted-foreground">
                    {g.items.length} file{g.items.length === 1 ? "" : "s"}, {fmt(sum(g.items))}
                  </div>
                  <div className="mt-1 text-sm text-muted-foreground">{g.hint}</div>
                </div>
                <Button variant={scope === g.title ? "default" : "secondary"} size="sm" className="mt-4" onClick={() => only(g)}>
                  {scope === g.title ? "Selected" : "Only these"}
                </Button>
              </div>
            ))}
          </div>
          {scope && (
            <p className="text-sm text-muted-foreground">
              Compressing only: {scope} ({count} files).{" "}
              <button className="font-semibold text-primary underline" onClick={() => patch({ items: allItems, scope: "" })}>
                Use all {all.length} files instead
              </button>
            </p>
          )}
        </section>
      )}

      <section className="mt-10 rounded-2xl border bg-card p-5">
        <h2 className="display text-xl font-bold">Duplicate files</h2>
        <p className="mt-1 text-sm text-muted-foreground">Exact copies waste space. This only looks, it never deletes.</p>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          {dup.phase === "idle" && (
            <Button variant="secondary" disabled={folders.length === 0} onClick={() => void findDuplicates()}>
              Look for duplicates
            </Button>
          )}
          {dup.phase === "busy" && (
            <span className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" /> {dup.text}
            </span>
          )}
          {dup.phase === "done" && (
            <>
              <span className="text-sm">
                {dup.groups === 0 ? "No duplicates found." : `${dup.groups} group${dup.groups === 1 ? "" : "s"} of identical files, about ${fmt(dup.wasted)} wasted.`}
              </span>
              {dup.groups > 0 && (
                <Button variant="outline" size="sm" onClick={() => window.open(classicUrl, "_blank")}>
                  Review them in the classic view
                </Button>
              )}
            </>
          )}
          {dup.phase === "error" && <span className="text-sm text-destructive">{dup.text}</span>}
          {folders.length === 0 && dup.phase === "idle" && <span className="text-sm text-muted-foreground">Needs a folder, not single files.</span>}
        </div>
      </section>

      <div className="mt-10 flex flex-wrap items-center justify-between gap-3">
        <BackButton onClick={() => patch({ step: "select" })} />
        <div className="flex gap-2">
          <ContinueButton onClick={() => patch({ step: "options" })} />
        </div>
      </div>
    </div>
  )
}
