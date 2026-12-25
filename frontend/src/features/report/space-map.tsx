import { useMemo, useState } from "react"
import { ReportCard, tint } from "@/features/report/report-card"
import { squarify } from "@/features/report/squarify"
import { toRow, type Row } from "@/features/report/rows"
import type { Item } from "@/shared/lib/api"
import { Button } from "@/shared/ui/button"
import { fmt } from "@/shared/lib/format"
import { useWidth } from "@/shared/hooks/use-width"
import { cn } from "@/shared/lib/utils"

const HEIGHT = 250
const FLOOR = 0.07 // every tile gets at least this share of the map, so small things stay visible

const sumSize = (list: Item[]) => list.reduce((s, i) => s + i.size, 0)
const pct = (share: number) => (share < 0.01 ? "<1%" : Math.round(share * 100) + "%")

// With only one folder there is nothing to compare, so the tiles become the big files,
// and everything small is grouped (all small photos become one tile).
function fileRows(items: Item[]): Row[] {
  const total = sumSize(items) || 1
  const sorted = [...items].sort((a, b) => b.size - a.size)
  const big = sorted.filter((i) => i.size >= total * 0.03).slice(0, 9)
  const ids = new Set(big.map((i) => i.id))
  const rows = big.map((i) => toRow(i.name, i.size, 1, [i]))
  const rest = sorted.filter((i) => !ids.has(i.id))
  const photos = rest.filter((i) => i.kind === "image")
  const videos = rest.filter((i) => i.kind !== "image")
  if (photos.length) rows.push(toRow(`${photos.length} photo${photos.length === 1 ? "" : "s"}`, sumSize(photos), photos.length, photos, true))
  if (videos.length) rows.push(toRow(`${videos.length} more video${videos.length === 1 ? "" : "s"}`, sumSize(videos), videos.length, videos, true))
  return rows
}

// Every folder (or file, when there is just one folder) is a tile, sized by how much space it takes up.
// Click a tile to see its share and compress just those files.
export function SpaceMap({ rows, items, onPick }: { rows: Row[]; items: Item[]; onPick: (items: Item[], title: string) => void }) {
  const [ref, width] = useWidth()
  const [chosen, setChosen] = useState("")
  const shown = useMemo(() => (rows.length >= 2 ? rows : fileRows(items)), [rows, items])
  const total = shown.reduce((s, r) => s + r.bytes, 0) || 1
  const fileCount = shown.reduce((s, r) => s + r.count, 0)
  const max = Math.max(1, ...shown.map((r) => r.bytes))
  const raised = shown.some((r) => r.bytes < total * FLOOR)
  const tiles = useMemo(
    () => squarify(shown.map((r) => ({ ...r, value: Math.max(r.bytes, total * FLOOR) })), { x: 0, y: 0, w: width, h: HEIGHT }),
    [shown, total, width],
  )
  if (shown.length < 2) return null
  const sel = shown.find((r) => r.name === chosen)
  return (
    <ReportCard title="Where the space goes">
      <p className="-mt-2 mb-3 text-sm text-muted-foreground">
        {fmt(total)} in {fileCount.toLocaleString()} files. Click a folder to act on it.
      </p>
      <div
        ref={ref}
        className="relative w-full"
        style={{ height: HEIGHT }}
        role="group"
        aria-label={"Size map: " + shown.map((r) => `${r.name} ${r.label}`).join(", ")}
      >
        {tiles.map((t, i) => {
          const strength = Math.round(24 + 76 * Math.sqrt(t.bytes / max))
          const dark = strength >= 55 && !t.other
          const on = t.name === chosen
          return (
            <div key={i + t.name} className="absolute p-[2px]" style={{ left: t.x, top: t.y, width: t.w, height: t.h }}>
              <button
                type="button"
                aria-pressed={on}
                title={`${t.name}: ${t.label}, ${t.count.toLocaleString()} file${t.count === 1 ? "" : "s"}`}
                onClick={() => setChosen(on ? "" : t.name)}
                className={cn(
                  "pop-in block h-full w-full overflow-hidden rounded-xl p-3 text-left transition duration-200 hover:-translate-y-0.5 hover:shadow-lg hover:brightness-110",
                  on && "ring-2 ring-foreground",
                  t.other && "bg-[repeating-linear-gradient(135deg,var(--muted)_0_8px,transparent_8px_16px)] ring-1 ring-border",
                )}
                style={{
                  background: t.other ? undefined : tint(strength),
                  color: dark ? "var(--primary-foreground)" : "var(--foreground)",
                  animationDelay: `${i * 60}ms`,
                }}
              >
                {t.w >= 84 && t.h >= 48 && (
                  <>
                    <div className="truncate text-sm font-semibold">{t.name}</div>
                    <div className="text-sm tabular-nums opacity-90">{t.label}</div>
                    {t.h >= 72 && (
                      <div className="mt-1 text-xs opacity-75">
                        {pct(t.bytes / total)}
                        {t.count > 1 && ` · ${t.count.toLocaleString()} files`}
                      </div>
                    )}
                  </>
                )}
              </button>
            </div>
          )
        })}
      </div>
      {raised && (
        <p className="mt-2 text-xs text-muted-foreground">
          Tiny folders are drawn a little bigger so you can still see them; the numbers are exact. The striped tile is many small folders together.
        </p>
      )}
      <div className="mt-3 flex min-h-12 flex-wrap items-center justify-between gap-3 rounded-xl bg-muted px-4 py-2.5" aria-live="polite">
        {sel ? (
          <>
            <div className="text-sm">
              <span className="font-semibold">{sel.name}</span>, {sel.label}, {pct(sel.bytes / total)} of the total, {sel.count.toLocaleString()} file
              {sel.count === 1 ? "" : "s"}
            </div>
            {sel.items && sel.items.length > 0 && (
              <Button size="sm" onClick={() => onPick(sel.items as Item[], sel.name)}>
                {sel.other ? "Compress all of these" : "Compress only this folder"}
              </Button>
            )}
          </>
        ) : (
          <span className="text-sm text-muted-foreground">Nothing selected</span>
        )}
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-muted-foreground">Show as a table</summary>
        <table className="mt-2 w-full">
          <tbody>
            {shown.map((r, i) => (
              <tr key={i + r.name} className="border-t">
                <td className="py-1 pr-3">{r.name}</td>
                <td className="py-1 pr-3 text-right tabular-nums">{r.label}</td>
                <td className="py-1 pr-3 text-right text-muted-foreground tabular-nums">{pct(r.bytes / total)}</td>
                <td className="py-1 text-right text-muted-foreground tabular-nums">{r.count.toLocaleString()} files</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </ReportCard>
  )
}
