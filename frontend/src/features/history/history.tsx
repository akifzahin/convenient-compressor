import { useEffect, useState } from "react"
import { Button } from "@/shared/ui/button"
import { Hero } from "@/shared/components/hero"
import { api, type HistoryRow } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"
import { useApp } from "@/shared/lib/store"

const num = (v: string | undefined) => Number(v) || 0

export function History() {
  const { returnTo, patch } = useApp()
  const [rows, setRows] = useState<HistoryRow[] | null>(null)

  useEffect(() => {
    void api<{ rows: HistoryRow[] }>("/api/history").then((r) => setRows(r.rows))
  }, [])

  const saved = (rows ?? []).reduce((s, r) => s + num(r.saved_bytes), 0)
  const files = (rows ?? []).reduce((s, r) => s + num(r.files_compressed), 0)

  return (
    <div className="max-w-3xl">
      <h1 className="display text-4xl font-extrabold tracking-tight sm:text-5xl">Your history</h1>
      {rows === null && <p className="mt-6 text-muted-foreground">Loading...</p>}
      {rows !== null && rows.length === 0 && <p className="mt-6 text-muted-foreground">Nothing here yet. Your finished runs will show up in this list.</p>}
      {rows !== null && rows.length > 0 && (
        <>
          <div className="mt-6">
            <Hero bytes={saved} label={`freed in total, across ${files} files (last ${rows.length} runs)`} />
          </div>
          <div className="mt-8 overflow-x-auto rounded-2xl border bg-card">
            <table className="w-full text-sm">
              <thead className="text-left text-muted-foreground">
                <tr>
                  <th className="p-3 font-medium">When</th>
                  <th className="p-3 font-medium">Files</th>
                  <th className="p-3 font-medium">Before</th>
                  <th className="p-3 font-medium">After</th>
                  <th className="p-3 font-medium">Saved</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.started} className="border-t">
                    <td className="p-3 whitespace-nowrap">{r.started}</td>
                    <td className="p-3 tabular-nums">{num(r.files_compressed)}</td>
                    <td className="p-3 whitespace-nowrap tabular-nums">{fmt(num(r.before_bytes))}</td>
                    <td className="p-3 whitespace-nowrap tabular-nums">{fmt(num(r.after_bytes))}</td>
                    <td className="p-3 font-semibold whitespace-nowrap text-[var(--success)] tabular-nums">
                      {fmt(num(r.saved_bytes))} {r.saved_percent ? `(${r.saved_percent}%)` : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <div className="mt-6">
        <Button variant="ghost" onClick={() => patch({ step: returnTo })}>
          Back
        </Button>
      </div>
    </div>
  )
}
