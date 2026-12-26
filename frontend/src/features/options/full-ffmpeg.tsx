import { useState } from "react"
import { Button } from "@/shared/ui/button"
import { Progress } from "@/shared/ui/progress"
import { api, sleep, type FFInfo, type FFStatus } from "@/shared/lib/api"
import { useApp } from "@/shared/lib/store"

// Shown when the installed FFmpeg lacks AV1 or graphics card support: replaces it with the full build.
export function FullFFmpeg() {
  const { ff, patch } = useApp()
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState("")
  const [pct, setPct] = useState(0)

  const get = async () => {
    setBusy(true)
    setMsg("Starting...")
    await api("/api/ffinstall")
    let s: FFStatus
    do {
      await sleep(800)
      s = await api<FFStatus>("/api/ffstatus")
      setMsg(s.msg)
      setPct(s.pct)
    } while (s.state !== "done" && s.state !== "error")
    if (s.state === "error") {
      setMsg("That didn't work: " + s.error)
    } else {
      const ff = await api<FFInfo>("/api/ffinfo", { gpu: true })
      patch(ff.gpu ? { ff, vspeed: "gpu" } : { ff })
      setMsg(ff.av1 && !ff.limited ? "" : "Downloaded, but it still can't do that. Updating your graphics driver may fix it.")
    }
    setBusy(false)
  }

  return (
    <div className="space-y-1">
      <Button variant="outline" size="sm" disabled={busy} onClick={() => void get()}>
        {ff?.limited ? "Get an FFmpeg that works with your graphics card" : "Get the full FFmpeg to use AV1"}
      </Button>
      {busy && <Progress value={pct || null} className="h-2" />}
      {msg && <p className="text-sm text-muted-foreground">{msg}</p>}
    </div>
  )
}
