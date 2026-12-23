import { useMemo, useState } from "react"
import { ReportCard, tint } from "@/features/report/report-card"
import type { Item } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
const STRENGTH = [0, 26, 48, 74, 100]

// One square per month, darker = more data that month. Shows when your files piled up.
export function TimelineGrid({ items }: { items: Item[] }) {
  const [hover, setHover] = useState("")
  const data = useMemo(() => {
    const cells = new Map<string, { bytes: number; count: number }>()
    for (const i of items) {
      if (!i.mtime) continue
      const d = new Date(i.mtime * 1000)
      const key = d.getFullYear() + "-" + d.getMonth()
      const c = cells.get(key) ?? { bytes: 0, count: 0 }
      c.bytes += i.size
      c.count += 1
      cells.set(key, c)
    }
    const years = [...new Set([...cells.keys()].map((k) => Number(k.split("-")[0])))].sort((a, b) => a - b).slice(-6)
    let max = 1
    for (const [k, v] of cells) if (years.includes(Number(k.split("-")[0]))) max = Math.max(max, v.bytes)
    return { cells, years, max }
  }, [items])
  if (data.cells.size < 1) return null

  return (
    <ReportCard title="When it piled up">
      <div className="mb-2 h-5 text-sm text-muted-foreground" aria-live="polite">
        {hover || "Point at a square to see that month"}
      </div>
      <div className="grid grid-cols-[2.5rem_repeat(12,minmax(0,1fr))] items-center gap-1 text-xs text-muted-foreground">
        <span />
        {MONTHS.map((m) => (
          <span key={m} className="text-center">
            {m[0]}
          </span>
        ))}
        {data.years.map((y, row) => (
          <Row key={y} year={y} row={row} data={data} setHover={setHover} />
        ))}
      </div>
      <div className="mt-4 flex items-center justify-end gap-1.5 text-xs text-muted-foreground">
        Less
        {STRENGTH.map((s, i) => (
          <span key={i} className="size-3.5 rounded-[4px]" style={{ background: s === 0 ? "var(--muted)" : tint(s) }} />
        ))}
        More
      </div>
    </ReportCard>
  )
}

function Row({
  year,
  row,
  data,
  setHover,
}: {
  year: number
  row: number
  data: { cells: Map<string, { bytes: number; count: number }>; max: number }
  setHover: (s: string) => void
}) {
  return (
    <>
      <span className="font-medium">{year}</span>
      {MONTHS.map((m, month) => {
        const c = data.cells.get(year + "-" + month)
        const bytes = c?.bytes ?? 0
        const level = bytes === 0 ? 0 : Math.min(4, Math.ceil(4 * Math.sqrt(bytes / data.max)))
        const text = c ? `${m} ${year}: ${fmt(bytes)} in ${c.count} file${c.count === 1 ? "" : "s"}` : `${m} ${year}: nothing`
        return (
          <div
            key={m}
            tabIndex={0}
            role="img"
            aria-label={text}
            onMouseEnter={() => setHover(text)}
            onFocus={() => setHover(text)}
            onMouseLeave={() => setHover("")}
            onBlur={() => setHover("")}
            className="pop-in h-6 rounded-md outline-none transition duration-150 hover:scale-110 focus-visible:ring-2 focus-visible:ring-ring"
            style={{
              background: level === 0 ? "var(--muted)" : tint(STRENGTH[level]),
              animationDelay: `${row * 50 + month * 18}ms`,
            }}
          />
        )
      })}
    </>
  )
}
