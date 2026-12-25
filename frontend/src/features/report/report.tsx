import { useMemo } from "react"
import { ContinueButton } from "@/shared/components/continue-button"
import { toRow, type Row } from "@/features/report/rows"
import { TypeSplit } from "@/features/report/type-split"
import { SpaceMap } from "@/features/report/space-map"
import { BigFiles } from "@/features/report/big-files"
import { TimelineGrid } from "@/features/report/timeline-grid"
import { SizeCards } from "@/features/report/size-cards"
import { Duplicates } from "@/features/report/duplicates"
import { Hero } from "@/shared/components/hero"
import type { Item } from "@/shared/lib/api"
import { baseName, dirName } from "@/shared/lib/format"
import { useApp } from "@/shared/lib/store"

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
  const folder: Row[] = dirs.slice(0, 6).map(([d, v]) => toRow(baseName(d), sum(v), v.length, v))
  const rest = dirs.slice(6).flatMap(([, v]) => v)
  if (rest.length) folder.push(toRow(`${dirs.length - 6} smaller folders`, sum(rest), rest.length, rest, true))

  return { type, folder }
}

export function Report() {
  const { allItems, items, scanNote, patch } = useApp()
  const all = useMemo(() => Object.values(allItems), [allItems])
  const rows = useMemo(() => buildRows(all), [all])
  const total = sum(all)

  // Goes to Options with only the chosen files.
  const pick = (list: Item[], title: string) => {
    const subset: Record<number, Item> = {}
    for (const i of list) subset[i.id] = i
    patch({ items: subset, scope: title, step: "options" })
  }

  // Files that were moved to the Recycle Bin must not stay in the list that gets compressed.
  const dropPaths = (paths: string[]) => {
    const gone = new Set(paths)
    const keep = (rec: Record<number, Item>) =>
      Object.fromEntries(Object.entries(rec).filter(([, v]) => !gone.has(v.path))) as unknown as Record<number, Item>
    patch({ allItems: keep(allItems), items: keep(items) })
  }

  return (
    <div>
      <h1 className="display text-4xl font-extrabold tracking-tight sm:text-5xl">Here's what we found</h1>
      {scanNote && <p className="mt-2 text-sm text-muted-foreground">Used the normal scan. {scanNote}</p>}
      <div className="mt-6">
        <Hero bytes={total} label={`across ${all.length} file${all.length === 1 ? "" : "s"}`} />
      </div>

      <div className="mt-8">
        <TypeSplit rows={rows.type} />
      </div>

      <div className="mt-10 space-y-5">
        <SpaceMap rows={rows.folder} items={all} onPick={pick} />
        <div className="grid gap-5 md:grid-cols-2">
          <BigFiles items={all} />
          <TimelineGrid items={all} />
        </div>
      </div>

      <div className="mt-10">
        <SizeCards items={all} onPick={pick} />
      </div>

      <div className="mt-10">
        <Duplicates totalBytes={total} onRemoved={dropPaths} />
      </div>

      <div className="mt-10 flex flex-wrap items-center justify-end gap-3">
        <ContinueButton onClick={() => patch({ items: allItems, scope: "", step: "options" })} />
      </div>
    </div>
  )
}
