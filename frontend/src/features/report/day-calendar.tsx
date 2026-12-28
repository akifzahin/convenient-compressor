import { useMemo, useState } from "react"
import { ReportCard, tint } from "@/features/report/report-card"
import { FileName } from "@/shared/components/file-name"
import type { Item } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"
import { cn } from "@/shared/lib/utils"

const STRENGTH = [0, 30, 52, 76, 100]
const LIST = 100 // rows added each time you reach the bottom of a day

const dayKey = (d: Date) => d.getFullYear() + "-" + d.getMonth() + "-" + d.getDate()
const label = (d: Date) => d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })
const files = (n: number) => `${n.toLocaleString()} file${n === 1 ? "" : "s"}`

// One square per day, like a commit chart: darker means more data. Click a day to see its files.
export function DayCalendar({ items }: { items: Item[] }) {
  const data = useMemo(() => {
    const days = new Map<string, { items: Item[]; bytes: number }>()
    const years = new Set<number>()
    for (const i of items) {
      if (!i.mtime) continue
      const d = new Date(i.mtime * 1000)
      years.add(d.getFullYear())
      const c = days.get(dayKey(d)) ?? { items: [], bytes: 0 }
      c.items.push(i)
      c.bytes += i.size
      days.set(dayKey(d), c)
    }
    let max = 1
    for (const c of days.values()) max = Math.max(max, c.bytes)
    return { days, max, years: [...years].sort((a, b) => b - a) }
  }, [items])
  const [pickedYear, setYear] = useState<number | null>(null)
  const [day, setDay] = useState("")
  const [shown, setShown] = useState(LIST)
  if (!data.years.length) return null
  const year = pickedYear !== null && data.years.includes(pickedYear) ? pickedYear : data.years[0]

  const cells: (Date | null)[] = Array.from({ length: new Date(year, 0, 1).getDay() }, () => null)
  for (let d = new Date(year, 0, 1); d.getFullYear() === year; d = new Date(year, d.getMonth(), d.getDate() + 1)) cells.push(d)
  const chosen = data.days.get(day)

  return (
    <ReportCard title="Your files by day">
      <div role="group" aria-label="Year" className="mb-3 flex flex-wrap gap-1">
        {data.years.map((y) => (
          <button
            key={y}
            type="button"
            aria-pressed={y === year}
            onClick={() => {
              setYear(y)
              setDay("")
            }}
            className={cn("rounded-full border px-3 py-1 text-sm", y === year ? "border-primary bg-primary text-primary-foreground" : "hover:bg-muted")}
          >
            {y}
          </button>
        ))}
      </div>
      <div className="overflow-x-auto pb-2">
        <div className="grid w-max grid-flow-col grid-rows-7 gap-[3px]">
          {cells.map((d, i) => {
            if (!d) return <span key={"pad" + i} className="size-3.5" />
            const c = data.days.get(dayKey(d))
            const level = c ? Math.max(1, Math.min(4, Math.ceil(4 * Math.sqrt(c.bytes / data.max)))) : 0
            const text = c ? `${label(d)}: ${files(c.items.length)}, ${fmt(c.bytes)}` : `${label(d)}: nothing`
            const style = { background: level ? tint(STRENGTH[level]) : "var(--muted)" }
            return c ? (
              <button
                key={dayKey(d)}
                type="button"
                title={text}
                aria-label={text}
                aria-pressed={day === dayKey(d)}
                onClick={() => {
                  setDay(dayKey(d))
                  setShown(LIST)
                }}
                className={cn("size-3.5 rounded-[3px] hover:ring-2 hover:ring-ring", day === dayKey(d) && "ring-2 ring-foreground")}
                style={style}
              />
            ) : (
              <span key={dayKey(d)} title={text} className="size-3.5 rounded-[3px]" style={style} />
            )
          })}
        </div>
      </div>
      <div className="mt-2 flex items-center justify-end gap-1.5 text-xs text-muted-foreground">
        Less
        {STRENGTH.map((s) => (
          <span key={s} className="size-3.5 rounded-[3px]" style={{ background: s ? tint(s) : "var(--muted)" }} />
        ))}
        More
      </div>
      {chosen ? (
        <div className="mt-3 rounded-xl bg-muted p-3">
          <p className="text-sm font-semibold">
            {label(new Date((chosen.items[0].mtime ?? 0) * 1000))}: {files(chosen.items.length)}, {fmt(chosen.bytes)}
          </p>
          <ul
            key={day}
            aria-label="Files from this day"
            className="mt-2 max-h-64 overflow-y-auto"
            onScroll={(e) => {
              const list = e.currentTarget
              if (list.scrollTop + list.clientHeight >= list.scrollHeight - 200) setShown((n) => Math.min(n + LIST, chosen.items.length))
            }}
          >
            {chosen.items.slice(0, shown).map((f) => (
              <li key={f.id} className="flex items-center gap-3 border-t py-1.5 text-sm">
                <span className="flex min-w-0 flex-1">
                  <FileName id={f.id} name={f.name} />
                </span>
                <span className="text-muted-foreground tabular-nums">{fmt(f.size)}</span>
              </li>
            ))}
          </ul>
          {chosen.items.length > shown && <p className="mt-2 text-xs text-muted-foreground">Scroll for {(chosen.items.length - shown).toLocaleString()} more</p>}
        </div>
      ) : (
        <p className="mt-3 text-sm text-muted-foreground">Click a green square to see that day's files.</p>
      )}
    </ReportCard>
  )
}
