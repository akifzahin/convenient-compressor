import { useEffect, useMemo, useState } from "react"
import { Button } from "@/shared/ui/button"
import { Checkbox } from "@/shared/ui/checkbox"
import { Input } from "@/shared/ui/input"
import { ChoiceCards, type Opt } from "@/shared/components/choice-cards"
import { SpeedCheck } from "./speed-check"
import { SqueezeBar } from "@/shared/components/squeeze-bar"
import { FolderBrowser } from "@/shared/components/folder-browser"
import { PreviewSlider } from "@/features/options/preview-slider"
import { api, sleep, type EstStatus, type FFInfo, type StartResp } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"
import { DEFAULT_OPTS, useApp, type ImgFmt, type Preset, type VCodec, type VSize, type VSpeed } from "@/shared/lib/store"

const PRESETS: Opt<Preset>[] = [
  { value: "balanced", title: "Recommended", hint: "Looks identical, much smaller" },
  { value: "max", title: "Smallest", hint: "Tiny files, tiny quality drop" },
  { value: "high", title: "Best quality", hint: "Extra safe, bigger files" },
  { value: "archive", title: "Lossless", hint: "Pixel-perfect copy" },
]

const VSIZES: Opt<VSize>[] = [
  { value: "gameplay", title: "Small (480p)", hint: "Gameplay clips, quick to upload" },
  { value: "balanced", title: "Standard (1080p)", hint: "Good for most videos" },
  { value: "high", title: "High quality (1080p)", hint: "Sharper, bigger" },
  { value: "keep4k", title: "Keep 4K", hint: "Only shrinks the file" },
]

const IMG_FORMATS: Opt<ImgFmt>[] = [
  { value: "webp", title: "WebP", hint: "Smallest. Google Photos and most apps open it" },
  { value: "jpeg", title: "JPEG", hint: "Opens everywhere, a bit bigger" },
]

const VCODECS: Opt<VCodec>[] = [
  { value: "hevc", title: "H.265 (HEVC)", hint: "Smallest. Modern phones and PCs" },
  { value: "h264", title: "H.264", hint: "Opens everywhere, bigger files" },
]

interface Estimate {
  before: number
  after: number
  guess: boolean
}

export function Options() {
  const { items, ff, preset, vsize, vspeed, imgfmt, vcodec, more, folders, files, recursive, outMode, outDir, protect, patch, allItems, scope } = useApp()
  const [browse, setBrowse] = useState(false)
  const [est, setEst] = useState<Estimate | "error" | null>(null)
  const [msg, setMsg] = useState("")
  const [busy, setBusy] = useState(false)

  const list = useMemo(() => Object.values(items), [items])
  const ids = useMemo(() => list.map((i) => i.id), [list])
  const photos = list.filter((i) => i.kind === "image")
  const videos = list.filter((i) => i.kind === "video")
  const sum = (a: { size: number }[]) => a.reduce((s, i) => s + i.size, 0)

  useEffect(() => {
    if (!ff || (ff.path && ff.gpu === undefined)) void api<FFInfo>("/api/ffinfo", { gpu: true }).then((f) => patch({ ff: f }))
  }, [ff, patch])

  const speeds: Opt<VSpeed>[] = [
    {
      value: "gpu",
      title: "Fast",
      hint: ff?.gpu ? "Uses your NVIDIA graphics card" : ff?.gpu === undefined ? "Checking your graphics card..." : "Needs an NVIDIA card (not found)",
      disabled: !ff?.gpu,
    },
    { value: "cpu", title: "Smaller files", hint: "Processor, medium speed" },
    { value: "slow", title: "Smallest files", hint: "Processor, slow, best for archiving" },
  ]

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
        for (const part of [s.result.images, s.result.videos]) {
          if (part) {
            before += part.bytes
            after += part.after
          }
        }
        setEst({ before, after, guess: s.result.videos?.how === "guess" })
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

  const saving = est && est !== "error" ? Math.max(0, est.before - est.after) : 0
  const percent = est && est !== "error" && est.before ? Math.round((saving / est.before) * 100) : 0

  return (
    <div>
      <h1 className="display text-4xl font-extrabold tracking-tight sm:text-5xl">
        {list.length} file{list.length === 1 ? "" : "s"} found
      </h1>
      <p className="mt-3 text-muted-foreground">
        {[
          photos.length ? `${photos.length} photo${photos.length === 1 ? "" : "s"}, ${fmt(sum(photos))}` : "",
          videos.length ? `${videos.length} video${videos.length === 1 ? "" : "s"}, ${fmt(sum(videos))}` : "",
        ]
          .filter(Boolean)
          .join("  ·  ")}
      </p>
      {scope && (
        <p className="mt-2 text-sm text-muted-foreground">
          Only compressing: {scope}.{" "}
          <button className="font-semibold text-primary underline" onClick={() => patch({ items: allItems, scope: "" })}>
            Use all {Object.keys(allItems).length} files instead
          </button>
        </p>
      )}

      <div className="mt-8 grid gap-10 lg:grid-cols-[1fr_340px]">
        <div className="space-y-9">
          {photos.length > 0 && (
            <section className="space-y-3">
              <h2 className="display text-xl font-bold">Photos and screenshots</h2>
              <ChoiceCards options={PRESETS} value={preset} onChange={(v) => patch({ preset: v })} />
              <h3 className="pt-2 font-semibold">Save photos as</h3>
              <ChoiceCards options={IMG_FORMATS} value={imgfmt} onChange={(v) => patch({ imgfmt: v })} />
            </section>
          )}

          {videos.length > 0 && (
            <>
              <section className="space-y-3">
                <h2 className="display text-xl font-bold">Video size</h2>
                <ChoiceCards options={VSIZES} value={vsize} onChange={(v) => patch({ vsize: v })} />
              </section>
              <section className="space-y-3">
                <h2 className="display text-xl font-bold">Video speed</h2>
                <ChoiceCards options={speeds} value={vspeed} onChange={(v) => patch({ vspeed: v })} />
                {videos[0] && <SpeedCheck file={videos[0].path} name={videos[0].name} disabled={!ff?.path} />}
                <h3 className="pt-2 font-semibold">Save videos as</h3>
                <ChoiceCards options={VCODECS} value={vcodec} onChange={(v) => patch({ vcodec: v })} />
                {ff && !ff.path && (
                  <div className="rounded-lg bg-[var(--warning-bg)] p-3 text-sm">
                    {ff.handbrake
                      ? "FFmpeg isn't installed, so HandBrake will be used (slower, bigger files). "
                      : "Videos need FFmpeg and will be skipped without it. "}
                    <button className="font-semibold underline" onClick={() => patch({ step: "setup" })}>
                      Set up FFmpeg
                    </button>
                  </div>
                )}
              </section>
            </>
          )}

          <section className="space-y-3">
            <h2 className="display text-xl font-bold">Where do the smaller copies go?</h2>
            <ChoiceCards
              options={[
                { value: "same", title: "Next to the originals", hint: "Easy to find" },
                { value: "other", title: "A folder I pick", hint: "Keeps things tidy" },
              ]}
              value={outMode}
              onChange={(v) => patch({ outMode: v })}
            />
            {outMode === "other" && (
              <div className="flex gap-2">
                <Input value={outDir} onChange={(e) => patch({ outDir: e.target.value })} placeholder="Folder for the smaller copies" />
                <Button variant="secondary" onClick={() => setBrowse(true)}>
                  Choose
                </Button>
              </div>
            )}
          </section>

          <PreviewSlider list={list} />

          <details className="rounded-xl border bg-card p-4">
            <summary className="cursor-pointer font-semibold">More options</summary>
            <div className="mt-4 space-y-4 text-sm">
              <label className="flex items-center gap-2">
                <Checkbox checked={more.skip_hevc} onCheckedChange={(v) => patch({ more: { ...more, skip_hevc: v === true } })} />
                Skip videos that are already H.265 (they rarely shrink)
              </label>
              <label className="flex flex-wrap items-center gap-2">
                Skip photos smaller than
                <Input
                  type="number"
                  min={0}
                  className="w-24"
                  value={more.min_img_kb}
                  onChange={(e) => patch({ more: { ...more, min_img_kb: Math.max(0, Number(e.target.value) || 0) } })}
                />
                KB
              </label>
              <label className="flex flex-wrap items-center gap-2">
                Photo details (date, camera, location)
                <select
                  className="rounded-md border bg-background px-2 py-1.5"
                  value={more.meta}
                  onChange={(e) => patch({ more: { ...more, meta: e.target.value as typeof more.meta } })}
                >
                  <option value="keep">Keep everything</option>
                  <option value="gps">Remove the location only</option>
                  <option value="all">Remove all details</option>
                </select>
              </label>
              <label className="flex flex-wrap items-center gap-2">
                When it's finished
                <select
                  className="rounded-md border bg-background px-2 py-1.5"
                  value={more.after}
                  onChange={(e) => patch({ more: { ...more, after: e.target.value as typeof more.after } })}
                >
                  <option value="none">Do nothing</option>
                  <option value="sleep">Put the PC to sleep</option>
                  <option value="shutdown">Shut the PC down</option>
                </select>
              </label>
            </div>
          </details>

          <label className="flex items-start gap-2.5 text-sm">
            <Checkbox className="mt-0.5" checked={protect} onCheckedChange={(v) => patch({ protect: v === true })} />
            <span>
              Leave special phone photos and HDR videos alone{" "}
              <span className="text-muted-foreground">(keeps Ultra HDR, Motion Photos and Dolby Vision intact)</span>
            </span>
          </label>
        </div>

        <aside className="order-first lg:order-last lg:sticky lg:top-6 lg:self-start">
          <div className="space-y-5 rounded-2xl border bg-card p-5">
            <div>
              <p className="text-sm text-muted-foreground">You'd save roughly</p>
              {est === "error" ? (
                <p className="mt-1 text-muted-foreground">Couldn't estimate, but you can still go ahead.</p>
              ) : (
                <p className="display text-5xl font-extrabold tracking-tight text-[var(--success)] tabular-nums">
                  {est ? fmt(saving) : "..."}
                </p>
              )}
              {est && est !== "error" && (
                <p className="text-sm text-muted-foreground">
                  about {percent}% smaller{est.guess ? " (videos: rough guess)" : ""}
                </p>
              )}
            </div>
            {est !== "error" && <SqueezeBar before={est ? est.before : sum(list)} after={est ? est.after : null} />}
            <div className="space-y-2">
              <Button size="lg" className="w-full" disabled={busy} onClick={() => void start()}>
                Start squeezing
              </Button>
              {msg && <p className="text-sm text-destructive">{msg}</p>}
            </div>
            <p className="text-xs text-muted-foreground">A guess from a few samples. Your originals are not touched.</p>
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
