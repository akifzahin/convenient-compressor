import { useEffect, useMemo, useState } from "react"
import { Button } from "@/shared/ui/button"
import { SqueezeBar } from "@/shared/components/squeeze-bar"
import { FolderBrowser } from "@/shared/components/folder-browser"
import { FineTune } from "@/features/options/fine-tune"
import { GOALS, goalOf } from "@/features/options/goals"
import { PreviewSlider } from "@/features/options/preview-slider"
import { api, sleep, type EstStatus, type FFInfo, type StartResp } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"
import { DEFAULT_OPTS, useApp } from "@/shared/lib/store"
import { cn } from "@/shared/lib/utils"

interface Estimate {
  before: number
  after: number
  seconds: number | null
  guess: boolean
}

// A rough, honest length of time.
function howLong(seconds: number) {
  if (seconds < 90) return "about a minute"
  if (seconds < 90 * 60) return `about ${Math.round(seconds / 60)} minutes`
  const hours = seconds / 3600
  return `about ${hours < 10 ? Math.round(hours * 2) / 2 : Math.round(hours)} hours`
}

export function Options() {
  const { items, ff, preset, vsize, vspeed, imgfmt, vcodec, more, folders, files, recursive, outMode, outDir, protect, patch, allItems, scope } = useApp()
  const [browse, setBrowse] = useState(false)
  const [est, setEst] = useState<Estimate | "error" | null>(null)
  const [msg, setMsg] = useState("")
  const [busy, setBusy] = useState(false)

  const list = useMemo(() => Object.values(items), [items])
  const ids = useMemo(() => list.map((i) => i.id), [list])
  const totals = useMemo(() => {
    const t = { photos: 0, videos: 0, bytes: 0, video: list.find((i) => i.kind === "video") }
    for (const i of list) {
      t.bytes += i.size
      if (i.kind === "image") t.photos++
      else t.videos++
    }
    return t
  }, [list])

  useEffect(() => {
    if (!ff || (ff.path && ff.gpu === undefined)) void api<FFInfo>("/api/ffinfo", { gpu: true }).then((f) => patch({ ff: f }))
  }, [ff, patch])

  // How much will it save? A background test on a few samples, restarted when the choices change.
  useEffect(() => {
    let alive = true
    setEst(null)
    const timer = window.setTimeout(async () => {
      await api("/api/qecancel")
      for (let i = 0; i < 30; i++) {
        const s = await api<EstStatus>("/api/qestatus")
        if (s.state !== "running") break
        await sleep(100)
      }
      if (!alive) return
      await api("/api/qestart", { ids, preset, vpreset: vsize, vmode: vspeed, imgfmt, vcodec })
      for (;;) {
        await sleep(500)
        if (!alive) {
          void api("/api/qecancel")
          return
        }
        const s = await api<EstStatus>("/api/qestatus")
        if (s.state === "running") continue
        if (s.state !== "done" || !s.result) {
          setEst("error")
          return
        }
        let before = 0
        let after = 0
        let seconds: number | null = 0
        for (const part of [s.result.images, s.result.videos]) {
          if (part) {
            before += part.bytes
            after += part.after
            seconds = seconds === null || part.seconds == null ? null : seconds + part.seconds
          }
        }
        setEst({ before, after, seconds, guess: s.result.videos?.how === "guess" })
        return
      }
    }, 400)
    return () => {
      alive = false
      window.clearTimeout(timer)
    }
  }, [ids, preset, vsize, vspeed, imgfmt, vcodec])


  const start = async (force = false) => {
    if (outMode === "other" && !outDir.trim()) {
      setMsg("Choose a folder for the smaller copies first.")
      return
    }
    setBusy(true)
    setMsg("")
    await api("/api/qecancel")
    const dir = outMode === "other" ? outDir.trim() : ""
    const r = await api<StartResp>("/api/start", {
      preset,
      outdir: dir,
      vpreset: vsize,
      ids,
      settings: { react: true, folders, files, recursive, preset, vsize, vspeed, imgfmt, vcodec, outMode, outDir, protect },
      opts: { ...DEFAULT_OPTS, ...more, protect, imgfmt, vcodec, vmode: vspeed, gpu: vspeed === "gpu" },
      force,
    })
    setBusy(false)
    if (r.error) {
      setMsg(r.error)
      return
    }
    if (r.confirm) {
      if (window.confirm(r.confirm + "\n\nGo ahead anyway?")) void start(true)
      return
    }
    void api("/api/settings", { set: { outMode, outdir: outDir, preset, vsize, vspeed, imgfmt, vcodec, protect } })
    patch({ step: "progress", results: {}, since: 0, total: r.total ?? ids.length, startedAt: Date.now(), outDirUsed: dir })
  }

  const goal = goalOf({ preset, imgfmt, vsize, vcodec, vspeed }, !!ff?.gpu, totals.photos > 0, totals.videos > 0)
  const saving = est && est !== "error" ? Math.max(0, est.before - est.after) : 0
  const percent = est && est !== "error" && est.before ? Math.round((saving / est.before) * 100) : 0

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="display text-3xl font-extrabold tracking-tight sm:text-4xl">How small should they get?</h1>
          <p className="mt-2 text-muted-foreground">
            {list.length.toLocaleString()} file{list.length === 1 ? "" : "s"}, {fmt(totals.bytes)}. Your originals are not touched.
          </p>
          {scope && (
            <p className="mt-1 text-sm text-muted-foreground">
              Only compressing: {scope}.{" "}
              <button className="font-semibold text-primary underline" onClick={() => patch({ items: allItems, scope: "" })}>
                Use all {Object.keys(allItems).length.toLocaleString()} files instead
              </button>
            </p>
          )}
        </div>
        <Button variant="outline" onClick={() => patch({ step: "select" })}>
          Change files
        </Button>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-5">
          <div role="group" aria-label="What matters most" className="grid gap-3 sm:grid-cols-3">
            {GOALS.map((g) => {
              const on = goal === g.id
              return (
                <button
                  key={g.id}
                  type="button"
                  aria-pressed={on}
                  onClick={() => patch({ ...g.set, vspeed: ff?.gpu ? "gpu" : "cpu" })}
                  className={cn(
                    "flex flex-col gap-1.5 rounded-2xl border-2 p-4 text-left transition outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    on ? "border-primary bg-primary/10" : "border-border bg-card hover:border-primary/60",
                  )}
                >
                  <span className="text-lg font-bold">{g.title}</span>
                  <span className="text-sm text-muted-foreground">{g.hint}</span>
                  {on && saving > 0 && <span className="font-semibold text-data">Saves about {fmt(saving)}</span>}
                </button>
              )
            })}
          </div>
          {!goal && <p className="text-sm text-muted-foreground">Custom: you set the details yourself. Pick a goal to reset them.</p>}

          {totals.videos > 0 && ff && !ff.path && (
            <div className="rounded-lg bg-[var(--warning-bg)] p-3 text-sm">
              {ff.handbrake ? "FFmpeg isn't installed, so HandBrake will be used (slower, bigger files). " : "Videos need FFmpeg and will be skipped without it. "}
              <button className="font-semibold underline" onClick={() => patch({ step: "setup" })}>
                Set up FFmpeg
              </button>
            </div>
          )}

          <PreviewSlider list={list} />
          <FineTune photos={totals.photos > 0} video={totals.video} onBrowse={() => setBrowse(true)} />
        </div>

        <aside className="lg:sticky lg:top-6 lg:self-start">
          <div className="space-y-4 rounded-2xl border bg-card p-5">
            <div>
              <p className="text-sm text-muted-foreground">You'd save roughly</p>
              {est === "error" ? (
                <p className="mt-1 text-muted-foreground">Couldn't estimate, but you can still go ahead.</p>
              ) : (
                <p className="display text-5xl font-extrabold tracking-tight text-data tabular-nums">{est ? fmt(saving) : "..."}</p>
              )}
              {est && est !== "error" && (
                <p className="text-sm text-muted-foreground">
                  about {percent}% smaller{est.guess ? " (videos: rough guess)" : ""}
                </p>
              )}
            </div>
            {est !== "error" && <SqueezeBar before={est ? est.before : totals.bytes} after={est ? est.after : null} />}
            <div className="flex justify-between gap-3 border-t pt-3 text-sm">
              <span className="text-muted-foreground">Time needed</span>
              <span className="text-right font-semibold">
                {est === null ? "Testing..." : est === "error" || est.seconds === null ? "Can't tell yet" : howLong(est.seconds)}
              </span>
            </div>
            <Button size="lg" className="w-full" disabled={busy} onClick={() => void start()}>
              Start squeezing
            </Button>
            {msg && <p className="text-sm text-destructive">{msg}</p>}
            <p className="text-xs text-muted-foreground">Savings and time are guesses from a few test samples.</p>
          </div>
        </aside>
      </div>
      {browse && (
        <FolderBrowser
          title="Where should the smaller copies go?"
          onClose={() => setBrowse(false)}
          onPick={(p) => {
            patch({ outDir: p })
            setBrowse(false)
          }}
        />
      )}
    </div>
  )
}
