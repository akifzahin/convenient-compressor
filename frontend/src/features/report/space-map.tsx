import { useMemo } from "react"
import { ReportCard, tint } from "@/features/report/report-card"
import { squarify } from "@/features/report/squarify"
import { toRow, type Row } from "@/features/report/rows"
import type { Item } from "@/shared/lib/api"
import { useWidth } from "@/shared/hooks/use-width"

const HEIGHT = 250

// With only one folder there is nothing to compare, so the tiles become the biggest files instead.
function fileRows(items: Item[]): Row[] {
  const sorted = [...items].sort((a, b) => b.size - a.size)
  const rows = sorted.slice(0, 11).map((i) => toRow(i.name, i.size, 1))
  const rest = sorted.slice(11)
  if (rest.length) rows.push(toRow(`${rest.length} other files`, rest.reduce((s, i) => s + i.size, 0), rest.length))
  return rows
}

// Every folder (or file, when there is just one folder) is a tile, sized by how much space it takes up.
export function SpaceMap({ rows, items }: { rows: Row[]; items: Item[] }) {
  const [ref, width] = useWidth()
  const shown = rows.length >= 2 ? rows : fileRows(items)
  const max = Math.max(1, ...shown.map((r) => r.bytes))
  const tiles = useMemo(
    () => squarify(shown.map((r) => ({ ...r, value: r.bytes })), { x: 0, y: 0, w: width, h: HEIGHT }),
    [shown, width],
  )
  if (shown.length < 2) return null
  return (
    <ReportCard title="Where the space goes">
      <div
        ref={ref}
        className="relative w-full"
        style={{ height: HEIGHT }}
        role="img"
        aria-label={"Size map: " + shown.map((r) => `${r.name} ${r.label}`).join(", ")}
      >
        {tiles.map((t, i) => {
          const strength = Math.round(24 + 76 * Math.sqrt(t.bytes / max))
          const dark = strength >= 55
          return (
            <div key={t.name} className="absolute p-[2px]" style={{ left: t.x, top: t.y, width: t.w, height: t.h }}>
              <div
                title={`${t.name}: ${t.label}, ${t.count} file${t.count === 1 ? "" : "s"}`}
                className="pop-in h-full w-full overflow-hidden rounded-xl p-3 transition duration-200 hover:-translate-y-0.5 hover:shadow-lg hover:brightness-110"
                style={{
                  background: tint(strength),
                  color: dark ? "var(--primary-foreground)" : "var(--foreground)",
                  animationDelay: `${i * 60}ms`,
                }}
              >
                {t.w >= 84 && t.h >= 48 && (
                  <>
                    <div className="truncate text-sm font-semibold">{t.name}</div>
                    <div className="text-sm tabular-nums opacity-90">{t.label}</div>
                    {t.h >= 72 && t.count > 1 && <div className="mt-1 text-xs opacity-75">{t.count} files</div>}
                  </>
                )}
              </div>
            </div>
          )
        })}
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-muted-foreground">Show as a table</summary>
        <table className="mt-2 w-full">
          <tbody>
            {shown.map((r) => (
              <tr key={r.name} className="border-t">
                <td className="py-1 pr-3">{r.name}</td>
                <td className="py-1 pr-3 text-right tabular-nums">{r.label}</td>
                <td className="py-1 text-right text-muted-foreground tabular-nums">{r.count} files</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </ReportCard>
  )
}
