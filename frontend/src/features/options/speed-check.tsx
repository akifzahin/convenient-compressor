import { useState } from "react"
import { Loader2 } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { api, sleep } from "@/shared/lib/api"

interface BenchRow {
  file: string
  label: string
  speed: number
  mbps: number
  ok: boolean
  err: string
}

interface BenchStatus {
  state: string
  text: string
  error: string
  result: { rows: BenchRow[]; error?: string } | null
}

// Compresses 10 seconds of one of the chosen videos in each mode, so the person can see which speed setting suits this computer.
export function SpeedCheck({ file, name, disabled }: { file: string; name: string; disabled: boolean }) {
  const [busy, setBusy] = useState(false)
  const [text, setText] = useState("")
  const [rows, setRows] = useState<BenchRow[] | null>(null)
  const [err, setErr] = useState("")

  const run = async () => {
    setBusy(true)
    setErr("")
    setRows(null)
    setText("Starting...")
    const r = await api<{ error?: string }>("/api/benchstart", {
      images: [],
      videos: [file],
      preset: "balanced",
      vkey: "gameplay",
      vgpu: true,
      vseconds: 10,
      tests: { video: true },
    })
    if (r.error) {
      setErr(r.error)
      setBusy(false)
      return
    }
    for (;;) {
      await sleep(900)
      const s = await api<BenchStatus>("/api/benchstatus")
      setText(s.text)
      if (s.state === "done") {
        setRows(s.result?.rows ?? [])
        if (s.result?.error) setErr(s.result.error)
        break
      }
      if (s.state === "error" || s.state === "cancelled") {
        setErr(s.error || "The test stopped.")
        break
      }
    }
    setBusy(false)
  }

  return (
    <div className="rounded-lg border p-3 text-sm">
      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" variant="secondary" disabled={disabled || busy} onClick={() => void run()}>
          {busy ? <Loader2 className="animate-spin" /> : null}
          Test the speed on this computer
        </Button>
        <span className="text-muted-foreground">Uses 10 seconds of {name}. Nothing is saved.</span>
      </div>
      {busy && <p className="mt-2 text-muted-foreground">{text}</p>}
      {err && <p className="mt-2 text-destructive">{err}</p>}
      {rows && rows.length > 0 && (
        <>
          <table className="mt-3 w-full">
            <thead className="text-left text-muted-foreground">
              <tr>
                <th className="py-1.5 font-medium">Mode</th>
                <th className="py-1.5 font-medium">Speed</th>
                <th className="py-1.5 font-medium">Size (Mbps)</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.label} className="border-t">
                  <td className="py-1.5">{r.label}</td>
                  <td className="py-1.5 tabular-nums">{r.ok ? `${r.speed.toFixed(1)}x real time` : "failed: " + r.err}</td>
                  <td className="py-1.5 tabular-nums">{r.ok ? r.mbps.toFixed(2) : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-muted-foreground">Higher speed is faster. A lower Mbps means a smaller file.</p>
        </>
      )}
    </div>
  )
}
