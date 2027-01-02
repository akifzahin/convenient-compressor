import { useMemo, useState } from "react"
import { ArrowLeft, ChevronRight, Eye, FolderOpen } from "lucide-react"
import { ReportCard } from "@/features/report/report-card"
import { fitLabel } from "@/features/report/fit-label"
import { squarify } from "@/features/report/squarify"
import type { Item } from "@/shared/lib/api"
import { Button } from "@/shared/ui/button"
import { fmt } from "@/shared/lib/format"
import { useWidth } from "@/shared/hooks/use-width"
import { view as openViewer } from "@/shared/lib/store"
import { cn } from "@/shared/lib/utils"

const HEIGHT = 260
const FLOOR = 0.04 // every tile gets at least this share of the map, so small things can still be clicked
const TOP = 7

// The darker the green, the bigger the share of what you are looking at.
const SCALE = [
  { from: 0.25, label: "over 25%", bg: "#14532d", fg: "#ffffff" },
  { from: 0.1, label: "10 to 25%", bg: "#15803d", fg: "#ffffff" },
  { from: 0.04, label: "4 to 10%", bg: "#4ade80", fg: "#052e16" },
  { from: 0, label: "under 4%", bg: "#bbf7d0", fg: "#052e16" },
]
const colourOf = (share: number) => SCALE.find((s) => share >= s.from) ?? SCALE[SCALE.length - 1]

interface Entry {
  item: Item
  parts: string[] // the folders above the file, below the folder everything has in common
}
interface Tile {
  id: string
  name: string
  bytes: number
  entries: Entry[]
  into: number | null // how deep "Look inside" goes; null when there is nothing to open
  mixed?: boolean // many small things together
}
interface View {
  label: string
  entries: Entry[]
  depth: number
}

const bytesOf = (list: Entry[]) => list.reduce((s, e) => s + e.item.size, 0)
const pct = (share: number) => (share < 0.01 ? "<1%" : share < 1 && share > 0.99 ? ">99%" : Math.round(share * 100) + "%")
const count = (n: number, word: string) => `${n.toLocaleString()} ${word}${n === 1 ? "" : "s"}`

// Splits every path once and drops the part all files share.
function toEntries(items: Item[]): Entry[] {
  const all = items.map((item) => ({ item, parts: item.path.split(/[\\/]/).filter(Boolean).slice(0, -1) }))
  let shared = all[0]?.parts.length ?? 0
  for (const e of all) {
    let i = 0
    while (i < shared && i < e.parts.length && e.parts[i] === all[0].parts[i]) i++
    shared = i
  }
  return all.map((e) => ({ item: e.item, parts: e.parts.slice(shared) }))
}

// The tiles of one level: its folders, and the files that sit directly in it.
function tilesOf(view: View): Tile[] {
  const folders = new Map<string, Entry[]>()
  const files: Entry[] = []
  for (const e of view.entries) {
    const name = e.parts[view.depth]
    if (name === undefined) files.push(e)
    else {
      const list = folders.get(name)
      if (list) list.push(e)
      else folders.set(name, [e])
    }
  }
  const out: Tile[] = [...folders].map(([name, entries]) => ({
    id: "d:" + name,
    name,
    bytes: bytesOf(entries),
    entries,
    into: view.depth + 1,
  }))
  if (folders.size === 0) {
    // Only files here: show the big ones on their own.
    for (const e of files) out.push({ id: "f:" + e.item.id, name: e.item.name, bytes: e.item.size, entries: [e], into: null })
  } else if (files.length) {
    out.push({ id: "files", name: "Files not in a subfolder", bytes: bytesOf(files), entries: files, into: null, mixed: true })
  }
  out.sort((a, b) => Number(!!a.mixed) - Number(!!b.mixed) || b.bytes - a.bytes)
  if (out.length <= TOP + 1) return out
  const rest = out.slice(TOP)
  const entries = rest.flatMap((t) => t.entries)
  const what = folders.size === 0 ? "smaller file" : "smaller folder"
  return [...out.slice(0, TOP), { id: "rest", name: count(rest.length, what), bytes: bytesOf(entries), entries, into: view.depth, mixed: true }]
}

// A map of where the space goes. Click a tile to see it, "Look inside" to open it.
export function SpaceMap({ items, onPick }: { items: Item[]; onPick: (items: Item[], title: string) => void }) {
  const [ref, width] = useWidth()
  const root = useMemo<View>(() => ({ label: "Everything", entries: toEntries(items), depth: 0 }), [items])
  const [inner, setInner] = useState<View[]>([])
  const [chosen, setChosen] = useState("")
  const stack = [root, ...inner]
  const view = stack[stack.length - 1]
  const shown = useMemo(() => tilesOf(view), [view])
  const total = shown.reduce((s, t) => s + t.bytes, 0) || 1
  // the "smaller folders" row can be the biggest of all, so it counts too
  const max = Math.max(1, ...shown.map((t) => t.bytes))
  const tiles = useMemo(
    () => squarify(shown.map((t) => ({ ...t, value: Math.max(t.bytes, total * FLOOR) })), { x: 0, y: 0, w: width, h: HEIGHT }),
    [shown, total, width],
  )
  if (items.length < 2) return null
  const sel = shown.find((t) => t.id === chosen)

  const open = (t: Tile) => {
    if (t.into === null) return
    setInner([...inner, { label: t.name, entries: t.entries, depth: t.into }])
    setChosen("")
  }
  const goTo = (level: number) => {
    setInner(inner.slice(0, level))
    setChosen("")
  }

  return (
    <ReportCard title="Where the space goes">
      <nav aria-label="Folder level" className="-mt-2 mb-1 flex min-h-8 flex-wrap items-center gap-1 text-sm">
        {inner.length > 0 && (
          <Button variant="ghost" size="sm" className="mr-1 size-8 px-0" title="Back one folder" aria-label="Back one folder" onClick={() => goTo(inner.length - 1)}>
            <ArrowLeft className="size-4" />
          </Button>
        )}
        {stack.map((v, i) => (
          <span key={i} className="flex items-center gap-1">
            {i > 0 && <ChevronRight className="size-3.5 text-muted-foreground" />}
            {i < stack.length - 1 ? (
              <button type="button" className="underline hover:text-primary" onClick={() => goTo(i)}>
                {v.label}
              </button>
            ) : (
              <span className="font-semibold">{v.label}</span>
            )}
          </span>
        ))}
      </nav>
      <p className="mb-3 text-sm text-muted-foreground">
        {fmt(total)} in {count(view.entries.length, "file")}. Bigger and darker green means more space. Double-click a folder to look inside.
      </p>

      <div ref={ref} className="relative w-full" style={{ height: HEIGHT }}>
        {tiles.map((t) => {
          const c = colourOf(t.bytes / total)
          const on = t.id === chosen
          const pad = t.w < 76 || t.h < 60 ? 3 : 10
          const fit = fitLabel(t.name, t.w - 4 - 2 * pad, t.h - 4 - 2 * pad)
          return (
            <div key={t.id} className="absolute p-[2px]" style={{ left: t.x, top: t.y, width: t.w, height: t.h }}>
              <button
                type="button"
                aria-pressed={on}
                title={`${t.name}: ${fmt(t.bytes)}`}
                onClick={() => setChosen(t.id)}
                onDoubleClick={() => open(t)}
                className={cn(
                  "pop-in flex h-full w-full flex-col items-start overflow-hidden rounded-lg text-left leading-tight transition hover:brightness-110",
                  on && "ring-4 ring-foreground ring-inset",
                  t.mixed && "bg-muted ring-1 ring-border",
                )}
                style={{ padding: pad, fontSize: fit.size, ...(t.mixed ? null : { background: c.bg, color: c.fg }) }}
              >
                {t.w >= 22 && t.h >= 22 && (
                  <div className={cn("max-h-full max-w-full", fit.mode === "up" && "[writing-mode:vertical-rl]")}>
                    <div className={cn("font-semibold", fit.mode === "wrap" ? "break-all" : "whitespace-nowrap")}>{t.name}</div>
                    <div className="whitespace-nowrap tabular-nums">
                      {pct(t.bytes / total)}
                      {fit.mode === "line" && t.w >= 130 && t.h >= 66 && <span className="opacity-80"> · {fmt(t.bytes)}</span>}
                    </div>
                  </div>
                )}
              </button>
            </div>
          )
        })}
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {SCALE.map((s) => (
          <span key={s.label} className="flex items-center gap-1.5">
            <span className="size-3 rounded-[3px] border" style={{ background: s.bg }} />
            {s.label}
          </span>
        ))}
        <span>Grey: many small things together</span>
      </div>

      <div className="mt-3 flex min-h-12 flex-wrap items-center justify-between gap-3 rounded-xl bg-muted px-4 py-2.5" aria-live="polite">
        {sel ? (
          <>
            <div className="min-w-0 text-sm">
              <span className="font-semibold">{sel.name}</span>, {fmt(sel.bytes)}, {count(sel.entries.length, "file")}
            </div>
            <div className="flex flex-wrap gap-2">
              {sel.into !== null && (
                <Button variant="outline" size="sm" onClick={() => open(sel)}>
                  <FolderOpen className="size-4" /> Look inside
                </Button>
              )}
              {sel.entries.length === 1 && (
                <Button variant="outline" size="sm" onClick={() => openViewer(sel.entries[0].item.id)}>
                  <Eye className="size-4" /> View
                </Button>
              )}
              <Button size="sm" onClick={() => onPick(sel.entries.map((e) => e.item), sel.name)}>
                Compress only this
              </Button>
            </div>
          </>
        ) : (
          <span className="text-sm text-muted-foreground">Click a tile or a row to act on it.</span>
        )}
      </div>

      <ul className="mt-3">
        {shown.map((t) => (
          <li key={t.id}>
            <button
              type="button"
              aria-pressed={t.id === chosen}
              onClick={() => setChosen(t.id)}
              onDoubleClick={() => open(t)}
              className={cn("flex w-full items-center gap-3 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-muted", t.id === chosen && "bg-muted")}
            >
              <span className="w-40 shrink-0 truncate">{t.name}</span>
              <span className="h-2.5 flex-1 rounded-full bg-muted">
                <span
                  className={cn("block h-full rounded-full", t.mixed && "bg-muted-foreground/50")}
                  style={{ width: `${Math.max(1, (t.bytes / max) * 100)}%`, background: t.mixed ? undefined : colourOf(t.bytes / total).bg }}
                />
              </span>
              <span className="w-20 shrink-0 text-right tabular-nums">{fmt(t.bytes)}</span>
              <span className="w-10 shrink-0 text-right text-muted-foreground tabular-nums">{pct(t.bytes / total)}</span>
            </button>
          </li>
        ))}
      </ul>
    </ReportCard>
  )
}
