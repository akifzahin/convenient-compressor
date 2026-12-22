import type { ReactNode } from "react"
import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { fmt } from "@/shared/lib/format"

export interface Row {
  name: string
  bytes: number
  count: number
  label: string
}

export const toRow = (name: string, bytes: number, count: number): Row => ({ name, bytes, count, label: fmt(bytes) })

function Tip({ active, payload }: { active?: boolean; payload?: { payload: Row }[] }) {
  if (!active || !payload?.length) return null
  const r = payload[0].payload
  return (
    <div className="rounded-lg border bg-popover px-3 py-2 text-sm text-popover-foreground shadow-md">
      <div className="font-semibold">{r.name}</div>
      <div className="text-muted-foreground">
        {fmt(r.bytes)} in {r.count} file{r.count === 1 ? "" : "s"}
      </div>
    </div>
  )
}

const tick = { fill: "var(--muted-foreground)", fontSize: 12 }

export function ChartCard({
  title,
  rows,
  orientation,
  children,
}: {
  title: string
  rows: Row[]
  orientation: "bars" | "columns"
  children?: ReactNode
}) {
  const height = orientation === "bars" ? Math.max(90, rows.length * 34 + 10) : 190
  return (
    <section className="rounded-2xl border bg-card p-5">
      <h3 className="display mb-3 text-lg font-bold">{title}</h3>
      <div role="img" aria-label={title + ": " + rows.map((r) => `${r.name} ${r.label}`).join(", ")}>
        <ResponsiveContainer width="100%" height={height}>
          {orientation === "bars" ? (
            <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 64, bottom: 0, left: 0 }}>
              <XAxis type="number" hide />
              <YAxis type="category" dataKey="name" width={112} tickLine={false} axisLine={false} tick={tick} interval={0} />
              <Tooltip content={<Tip />} cursor={{ fill: "var(--muted)", opacity: 0.5 }} />
              <Bar dataKey="bytes" fill="var(--primary)" radius={[0, 4, 4, 0]} barSize={14} isAnimationActive={false}>
                <LabelList dataKey="label" position="right" fill="var(--foreground)" fontSize={12} />
              </Bar>
            </BarChart>
          ) : (
            <BarChart data={rows} margin={{ top: 18, right: 8, bottom: 0, left: 8 }}>
              <XAxis dataKey="name" tickLine={false} axisLine={{ stroke: "var(--border)" }} tick={tick} interval={0} />
              <YAxis hide />
              <Tooltip content={<Tip />} cursor={{ fill: "var(--muted)", opacity: 0.5 }} />
              <Bar dataKey="bytes" fill="var(--primary)" radius={[4, 4, 0, 0]} maxBarSize={26} isAnimationActive={false}>
                <LabelList dataKey="label" position="top" fill="var(--foreground)" fontSize={11} />
              </Bar>
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-muted-foreground">Show as a table</summary>
        <table className="mt-2 w-full">
          <tbody>
            {rows.map((r) => (
              <tr key={r.name} className="border-t">
                <td className="py-1 pr-3">{r.name}</td>
                <td className="py-1 pr-3 text-right tabular-nums">{r.label}</td>
                <td className="py-1 text-right text-muted-foreground tabular-nums">{r.count} files</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
      {children}
    </section>
  )
}
