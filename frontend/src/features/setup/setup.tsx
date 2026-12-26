import { useCallback, useEffect, useRef, useState } from "react"
import { CheckCircle2, CircleAlert, Loader2 } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Card, CardContent } from "@/shared/ui/card"
import { Input } from "@/shared/ui/input"
import { Progress } from "@/shared/ui/progress"
import { api, sleep, type FFInfo, type FFStatus } from "@/shared/lib/api"
import { useApp } from "@/shared/lib/store"

function Row({ state, title, detail }: { state: "ok" | "warn" | "busy"; title: string; detail: string }) {
  return (
    <div className="flex items-start gap-3 py-2">
      {state === "ok" && <CheckCircle2 className="mt-0.5 size-5 text-[var(--success)]" />}
      {state === "warn" && <CircleAlert className="mt-0.5 size-5 text-amber-500" />}
      {state === "busy" && <Loader2 className="mt-0.5 size-5 animate-spin text-muted-foreground" />}
      <div>
        <div className="font-semibold">{title}</div>
        <div className="text-sm text-muted-foreground">{detail}</div>
      </div>
    </div>
  )
}

export function Setup() {
  const { ff, patch } = useApp()
  const [checking, setChecking] = useState(true)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState("")
  const [pct, setPct] = useState(0)
  const [err, setErr] = useState("")
  const [manual, setManual] = useState("")

  const check = useCallback(async () => {
    setChecking(true)
    const f = await api<FFInfo>("/api/ffinfo", { gpu: true })
    patch({ ff: f, vspeed: f.gpu ? "gpu" : "cpu" })
    setChecking(false)
    return f
  }, [patch])

  const goOn = useCallback(() => {
    patch({ setupDone: true })
    window.setTimeout(() => {
      if (useApp.getState().step === "setup") patch({ step: useApp.getState().afterSetup })
    }, 900)
  }, [patch])

  const installRef = useRef<() => Promise<void>>(async () => undefined)
  const autoTried = useRef(false)

  useEffect(() => {
    let alive = true
    void check().then((f) => {
      if (!alive) return
      if (f.path && !f.fix) goOn()
      else if (!autoTried.current) {
        autoTried.current = true // the person already chose videos, so fetch the tool without another click
        void installRef.current()
      }
    })
    return () => {
      alive = false
    }
  }, [check, goOn])

  const install = async () => {
    setBusy(true)
    setErr("")
    setMsg("Starting...")
    setPct(0)
    let failed = false
    await api("/api/ffinstall")
    for (;;) {
      await sleep(800)
      const s = await api<FFStatus>("/api/ffstatus")
      setMsg(s.msg)
      setPct(s.pct)
      if (s.state === "error") {
        setErr(s.error)
        failed = true
        break
      }
      if (s.state === "done") break
    }
    setBusy(false)
    const f = await check()
    if (f.path && !failed) goOn()
  }

  installRef.current = install

  const useMyFile = async () => {
    const r = await api<{ ok?: boolean; error?: string }>("/api/ffsetpath", { path: manual })
    if (r.error) {
      setErr(r.error)
      return
    }
    setErr("")
    const f = await check()
    if (f.path) goOn()
  }

  const ready = !!ff?.path
  return (
    <div className="max-w-3xl py-4">
      <h1 className="display text-4xl font-extrabold tracking-tight">One quick thing first</h1>
      <p className="mt-2 mb-6 text-muted-foreground">Your videos need a free tool called FFmpeg. We'll get it once, then you won't see this again.</p>

      <Card>
        <CardContent className="space-y-1">
          <Row
            state={(checking && !ff) || busy ? "busy" : ready ? "ok" : "warn"}
            title="Video tool (FFmpeg)"
            detail={
              checking && !ff
                ? "Checking..."
                : busy && ready
                  ? "Getting a copy that works with your graphics card. This only happens once."
                  : ready
                  ? `Ready, version ${ff?.version ?? ""}`
                  : "No working copy found. It is a free, trusted tool, needed only for videos (one download, kept for next time)."
            }
          />
          <Row
            state={checking && !ff ? "busy" : ff?.gpu ? "ok" : "warn"}
            title="Graphics card boost"
            detail={
              ff?.gpu
                ? "Graphics card found. Fast video mode is available."
                : ff?.limited
                  ? "Your FFmpeg can't use the graphics card. You can get one that does on the Options page."
                  : ready
                  ? "No supported graphics card detected. Videos will use the processor (slower, smaller files)."
                  : "Checked once FFmpeg is ready."
            }
          />

          {(busy || err || (!ready && !checking)) && (
            <div className="space-y-4 pt-4">
              {busy && (
                <div className="space-y-2">
                  <Progress value={pct || null} />
                  <p className="text-sm text-muted-foreground">{msg}</p>
                </div>
              )}
              {err && (
                <div className="rounded-lg bg-[var(--warning-bg)] p-3 text-sm">
                  <p className="font-semibold">That didn't work: {err}</p>
                  <p className="mt-1 text-muted-foreground" hidden={ready}>
                    You can also install it yourself. Open a terminal and run{" "}
                    <code className="rounded bg-muted px-1">winget install Gyan.FFmpeg</code>, then press Check again.
                  </p>
                </div>
              )}
              {!ready && (
              <>
              <div className="flex flex-wrap gap-2">
                <Button onClick={install} disabled={busy}>
                  Download FFmpeg
                </Button>
                <Button variant="outline" onClick={() => void check()} disabled={busy}>
                  Check again
                </Button>
              </div>
              <div className="flex gap-2">
                <Input
                  value={manual}
                  onChange={(e) => setManual(e.target.value)}
                  placeholder="Already have it? Paste the path to ffmpeg.exe or its folder"
                />
                <Button variant="secondary" onClick={useMyFile} disabled={!manual.trim()}>
                  Use this
                </Button>
              </div>
              </>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      <div className="mt-6 flex justify-end">
        <Button
          variant={ready ? "default" : "ghost"}
          onClick={() => patch({ setupDone: true, step: useApp.getState().afterSetup })}
        >
          {busy && ready ? "Skip for now" : ready ? "Continue" : "Skip videos and continue"}
        </Button>
      </div>
    </div>
  )
}
