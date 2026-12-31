import { useEffect, useMemo, useState } from "react"
import { Replace, Trash2 } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { SqueezeBar } from "@/shared/components/squeeze-bar"
import { FolderBrowser } from "@/shared/components/folder-browser"
import { FineTune } from "@/features/options/fine-tune"
import { GOALS, goalOf, presetFor } from "@/features/options/goals"
import { Progress } from "@/shared/ui/progress"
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
  problem?: string
}

// A rough, honest length of time.
function howLong(seconds: number) {
  if (seconds < 90) return "about a minute"
  if (seconds < 90 * 60) return `about ${Math.round(seconds / 60)} minutes`
  const hours = seconds / 3600
  return `about ${hours < 10 ? Math.round(hours * 2) / 2 : Math.round(hours)} hours`
}

export function Options() {
  const { items, ff, preset, vres, vfps, vq, vaudio, maxside, recycle, replace, vspeed, imgfmt, vcodec, skipEff, skipTest, stopAfter, more, folders, files, recursive, outMode, outDir, protect, copyRest, patch, allItems, scope } = useApp()
  const [browse, setBrowse] = useState(false)
  const [est, setEst] = useState<Estimate | "error" | null>(null)
  const [estPct, setEstPct] = useState<number | null>(null)
  const [videoEst, setVideoEst] = useState<{ crf: number; before: number; after: number } | null>(null) // the last measured one
  const [msg, setMsg] = useState("")
  const [busy, setBusy] = useState(false)

  const vpreset = presetFor(vres, vq)
  const video = useMemo(() => ({ h: vres, fps: vfps, crf: vq, audio: vaudio }), [vres, vfps, vq, vaudio])
  const choices = { outMode, outdir: outDir, preset, vres, vfps, vq, vaudio, maxside, vspeed, imgfmt, vcodec, protect, copyRest, skipEff, skipTest, stopAfter }

  const list = useMemo(() => Object.values(items), [items])
  const ids = useMemo(() => list.map((i) => i.id), [list])
  const totals = useMemo(() => {
    const t = { photos: 0, videos: 0, bytes: 0, }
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
    setEstPct(null)
    const timer = window.setTimeout(async () => {
      await api("/api/qecancel")
      for (let i = 0; i < 30; i++) {
        const s = await api<EstStatus>("/api/qestatus")
        if (s.state !== "running") break
        await sleep(100)
      }
      if (!alive) return
      // the last test may still be stopping: ask again until the new one is accepted
      for (;;) {
        const r = await api<{ error?: string }>("/api/qestart", { ids, preset, vpreset, video, vmode: vspeed, imgfmt, vcodec, maxside })
        if (!r.error) break
        await sleep(300)
        if (!alive) return
      }
      for (;;) {
        await sleep(500)
        if (!alive) {
          void api("/api/qecancel")
          return
        }
        const s = await api<EstStatus>("/api/qestatus")
        if (s.state === "running") {
          if (s.total) setEstPct(((s.done ?? 0) / s.total) * 100)
          continue
        }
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
        const v = s.result.videos
        if (v) setVideoEst({ crf: video.crf, before: v.bytes, after: v.after })
        setEst({ before, after, seconds, guess: s.result.videos?.how === "guess", problem: s.result.videos?.error })
        return
      }
    }, 400)
    return () => {
      alive = false
      window.clearTimeout(timer)
    }
  }, [ids, preset, vpreset, video, vspeed, imgfmt, vcodec, maxside])


  const start = async (force = false) => {
    if (outMode === "other" && !outDir.trim()) {
      setMsg("Choose a folder for the smaller copies first.")
      return
    }
    if (recycle && !force && !window.confirm("When it's finished, originals that have a checked, good copy will be moved to the Recycle Bin. Go ahead?")) return
    if (replace && !force && !window.confirm("Each original will be DELETED FOR GOOD as soon as its copy passes a check. This can't be undone. Go ahead?")) return
    setBusy(true)
    setMsg("")
    await api("/api/qecancel")
    const dir = outMode === "other" ? outDir.trim() : ""
    const body = {
      preset,
      outdir: dir,
      roots: folders,
      vpreset,
      video,
      ids,
      settings: {} as Record<string, unknown>,
      opts: { ...DEFAULT_OPTS, meta: more.meta, after: more.after, protect, imgfmt, vcodec, maxside, recycle, replace, skip_efficient: skipEff, skip_test: skipTest, stop_after: stopAfter, copy_rest: copyRest, vmode: vspeed, gpu: vspeed === "gpu" },
      force,
    }
    // Everything needed to carry straight on after the app was closed.
    body.settings = {
      react: true,
      folders,
      files,
      recursive,
      ...choices,
      resume: { preset, vpreset, video, opts: body.opts },
      only: list.length < Object.keys(allItems).length ? list.map((i) => i.path) : null, // just part of what was scanned
    }
    const r = await api<StartResp>("/api/start", body)
    setBusy(false)
    if (r.error) {
      setMsg(r.error)
      return
    }
    if (r.confirm) {
      if (window.confirm(r.confirm + "\n\nGo ahead anyway?")) void start(true)
      return
    }
    void api("/api/settings", { set: choices })
    patch({ step: "progress", lastStart: body, earlier: {}, recycle: false, replace: false, recycled: null, results: {}, since: 0, total: r.total ?? ids.length, startedAt: Date.now(), outDirUsed: dir })
  }

  const goal = goalOf({ preset, imgfmt, maxside, vres, vfps, vq, vaudio, vcodec, vspeed }, !!ff?.gpu, totals.photos > 0, totals.videos > 0)
  const saving = est && est !== "error" ? Math.max(0, est.before - est.after) : 0
  const percent = est && est !== "error" && est.before ? Math.round((saving / est.before) * 100) : 0

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="display text-3xl font-extrabold tracking-tight sm:text-4xl">How small should they get?</h1>
          <p className="mt-2 text-muted-foreground">
            {list.length.toLocaleString()} file{list.length === 1 ? "" : "s"}, {fmt(totals.bytes)}. {replace ? "Each original is deleted once its copy is checked." : recycle ? "Originals go to the Recycle Bin afterwards." : "Your originals are kept."}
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
              {ff.handbrake ? "No working FFmpeg was found, so HandBrake will be used (slower, bigger files). " : "Videos need FFmpeg and will be skipped without it. "}
              <button className="font-semibold underline" onClick={() => patch({ step: "setup" })}>
                Set up FFmpeg
              </button>
            </div>
          )}

          <PreviewSlider list={list} />
          <FineTune photos={totals.photos > 0} videos={totals.videos > 0} videoEst={videoEst} onBrowse={() => setBrowse(true)} />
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
              {est === null && <Progress value={estPct} className="mt-2 h-2" />}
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
                {est === null ? "Working it out..." : est === "error" || est.seconds === null ? "Can't tell" : howLong(est.seconds)}
              </span>
            </div>
            {est && est !== "error" && est.problem && (
              <p className="text-xs break-words text-destructive">The video test failed, so this is a rough guess. {est.problem}</p>
            )}
            <label className="flex items-center justify-between gap-3 text-sm">
              <span className="text-muted-foreground">Stop after</span>
              <select className="rounded-md border bg-background px-2 py-1.5" value={stopAfter} onChange={(e) => patch({ stopAfter: Number(e.target.value) })}>
                <option value={0}>All done</option>
                {[1, 2, 4, 8, 12].map((h) => (
                  <option key={h} value={h}>
                    {h} hour{h === 1 ? "" : "s"}
                  </option>
                ))}
              </select>
            </label>
            {stopAfter > 0 && <p className="text-xs text-muted-foreground">Biggest savings go first. It finishes the file it's on, and the rest wait for next time.</p>}
            <label className="flex items-center justify-between gap-3 text-sm">
              <span className="text-muted-foreground">When finished</span>
              <select
                className="rounded-md border bg-background px-2 py-1.5"
                value={more.after}
                onChange={(e) => patch({ more: { ...more, after: e.target.value as typeof more.after } })}
              >
                <option value="none">Do nothing</option>
                <option value="sleep">Sleep the PC</option>
                <option value="shutdown">Shut down</option>
              </select>
            </label>
            <Button variant={recycle ? "default" : "outline"} aria-pressed={recycle} className="h-auto w-full py-2 whitespace-normal" onClick={() => patch({ recycle: !recycle, replace: false })}>
              <Trash2 />
              {recycle ? "Will move originals to Recycle Bin" : "Move originals to Recycle Bin"}
            </Button>
            <Button variant={replace ? "destructive" : "outline"} aria-pressed={replace} className="h-auto w-full py-2 whitespace-normal" onClick={() => patch({ replace: !replace, recycle: false })}>
              <Replace />
              {replace ? "Replace as I go is on" : "Replace as I go (saves space)"}
            </Button>
            {replace && (
              <div role="note" className="space-y-1 rounded-lg bg-[var(--warning-bg)] p-3 text-sm">
                <p className="font-semibold">⚠️ Originals are deleted for good</p>
                <ul className="list-disc space-y-1 pl-4">
                  <li>Each one goes right after its copy is checked.</li>
                  <li>Not to the Recycle Bin. You can't undo it.</li>
                  <li>The check can't tell if a copy looks good. Try a few files first.</li>
                </ul>
                <p>Only use this when your drive is nearly full.</p>
              </div>
            )}
            <Button size="lg" className="w-full" disabled={busy} onClick={() => void start()}>
              Compress now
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
