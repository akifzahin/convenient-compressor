import { useMemo } from "react"
import { ContinueButton } from "@/shared/components/continue-button"
import { toRow, type Row } from "@/features/report/rows"
import { Tally } from "@/shared/components/tally"
import { useSavings } from "@/features/report/use-savings"
import { WorthChart } from "@/features/report/worth-chart"
import { SpecialNote } from "@/features/report/special-note"
import { TypeSplit } from "@/features/report/type-split"
import { SpaceMap } from "@/features/report/space-map"
import { BigFiles } from "@/features/report/big-files"
import { TimelineGrid } from "@/features/report/timeline-grid"
import { SizeCards } from "@/features/report/size-cards"
import { Duplicates } from "@/features/report/duplicates"
import { Similar } from "@/features/report/similar"
import { Hero } from "@/shared/components/hero"
import type { Item } from "@/shared/lib/api"
import { useApp } from "@/shared/lib/store"

const sum = (a: Item[]) => a.reduce((s, i) => s + i.size, 0)

function buildRows(list: Item[]) {
  const photos = list.filter((i) => i.kind === "image")
  const videos = list.filter((i) => i.kind === "video")
  const type: Row[] = []
  if (photos.length) type.push(toRow("Photos", sum(photos), photos.length))
  if (videos.length) type.push(toRow("Videos", sum(videos), videos.length))

  return { type }
}

export function Report() {
  const { allItems, items, scanNote, patch } = useApp()
  const all = useMemo(() => Object.values(allItems), [allItems])
  const rows = useMemo(() => buildRows(all), [all])
  const total = sum(all)
  const { savings, progress, percent } = useSavings(all.length)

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

      <SpecialNote items={all} />

      <div className="mt-8">
        <TypeSplit rows={rows.type} />
      </div>

      <div className="mt-10 space-y-5">
        <Tally />
        <WorthChart items={all} savings={savings} progress={progress} percent={percent} onPick={pick} />
        <SpaceMap key={all.length} items={all} onPick={pick} />
        <div className="grid gap-5 md:grid-cols-2">
          <BigFiles items={all} savings={savings} onPick={pick} />
          <TimelineGrid items={all} />
        </div>
      </div>

      <div className="mt-10">
        <SizeCards items={all} onPick={pick} />
      </div>

      <div className="mt-10">
        <Duplicates totalBytes={total} onRemoved={dropPaths} />
        <Similar onRemoved={dropPaths} />
      </div>

      <div className="mt-10 flex flex-wrap items-center justify-end gap-3">
        <ContinueButton onClick={() => patch({ items: allItems, scope: "", step: "options" })} />
      </div>
    </div>
  )
}
