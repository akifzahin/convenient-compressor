import { useState } from "react"
import { Loader2 } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Card, CardContent } from "@/shared/ui/card"
import { api, sleep } from "@/shared/lib/api"
import { baseName } from "@/shared/lib/format"
import { useApp } from "@/shared/lib/store"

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

export function Speed() {
  const { returnTo, patch } = useApp()
  const [file, setFile] = useState("")
  const [busy, setBusy] = useState(false)
  const [text, setText] = useState("")
  const [rows, setRows] = useState<BenchRow[] | null>(null)
  const [err, setErr] = useState("")

  const choose = async () => {
    const r = await api<{ paths?: string[]; error?: string }>("/api/pickfiles", { kind: "video" })
    if (r.error) setErr(r.error)
    else if (r.paths?.[0]) {
      setFile(r.paths[0])
      setErr("")
    }
  }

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
    <div className="max-w-3xl">
      <h1 className="display text-4xl font-extrabold tracking-tight sm:text-5xl">Speed test</h1>
      <p className="mt-3 max-w-xl text-muted-foreground">
        Compresses 10 seconds of one video each way, so you can see which mode is best on this computer. Nothing is saved.
      </p>
      <Card className="mt-6">
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="secondary" onClick={() => void choose()} disabled={busy}>
              Choose a video
            </Button>
            <span className="truncate text-sm text-muted-foreground">{file ? baseName(file) : "No video chosen yet"}</span>
          </div>
          <Button disabled={!file || busy} onClick={() => void run()}>
            {busy ? <Loader2 className="animate-spin" /> : null}
            Run the test
          </Button>
          {busy && <p className="text-sm text-muted-foreground">{text}</p>}
          {err && <p className="text-sm text-destructive">{err}</p>}
          {rows && rows.length > 0 && (
            <table className="w-full text-sm">
              <thead className="text-left text-muted-foreground">
                <tr>
                  <th className="py-2 font-medium">Mode</th>
                  <th className="py-2 font-medium">Speed</th>
                  <th className="py-2 font-medium">Size (Mbps)</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.label} className="border-t">
                    <td className="py-2">{r.label}</td>
                    <td className="py-2 tabular-nums">{r.ok ? `${r.speed.toFixed(1)}x real time` : "failed: " + r.err}</td>
                    <td className="py-2 tabular-nums">{r.ok ? r.mbps.toFixed(2) : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {rows && rows.length > 0 && (
            <p className="text-sm text-muted-foreground">Higher speed is faster. A lower Mbps means a smaller file.</p>
          )}
        </CardContent>
      </Card>
      <div className="mt-6">
        <Button variant="ghost" disabled={busy} onClick={() => patch({ step: returnTo })}>
          Back
        </Button>
      </div>
    </div>
  )
}
