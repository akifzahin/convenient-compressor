import { useEffect, useMemo, useState } from "react"
import { Loader2 } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { presetFor } from "@/features/options/goals"
import { api, type Item, type PreviewResp } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"
import { useApp } from "@/shared/lib/store"

// Compress one sample with the current choices and let the person drag between before and after.
export function PreviewSlider({ list }: { list: Item[] }) {
  const { preset, vres, vfps, vq, vaudio, maxside, vspeed, imgfmt, vcodec, ff } = useApp()
  const photos = useMemo(() => list.filter((i) => i.kind === "image").sort((a, b) => a.size - b.size), [list])
  const videos = useMemo(() => list.filter((i) => i.kind === "video").sort((a, b) => a.size - b.size), [list])
  const [kind, setKind] = useState<"image" | "video">(photos.length ? "image" : "video")
  const [busy, setBusy] = useState(false)
  const [res, setRes] = useState<PreviewResp | null>(null)
  const [pos, setPos] = useState(50)
  const [sample, setSample] = useState(0)

  // An old comparison would be misleading once the choices change.
  useEffect(() => setRes(null), [preset, vres, vfps, vq, vaudio, maxside, vspeed, imgfmt, vcodec])

  const pool = kind === "image" ? photos : videos
  const pick = pool.length ? pool[Math.min(pool.length - 1, Math.floor(pool.length / 2) + sample) % pool.length] : null

  const run = async (nextSample = sample) => {
    const target = pool.length ? pool[Math.min(pool.length - 1, Math.floor(pool.length / 2) + nextSample) % pool.length] : null
    if (!target) return
    setBusy(true)
    setRes(null)
    const r = await api<PreviewResp>("/api/preview", {
      id: target.id,
      preset,
      vpreset: presetFor(vres, vq),
      video: { h: vres, fps: vfps, crf: vq, audio: vaudio },
      vmode: vspeed,
      imgfmt,
      vcodec,
      maxside,
    })
    setBusy(false)
    setRes(r)
    setPos(50)
  }

  const another = () => {
    const n = sample + 1
    setSample(n)
    void run(n)
  }

  const canVideo = videos.length > 0 && !!ff?.path
  return (
    <section className="space-y-3 rounded-2xl border bg-card p-5">
      <h2 className="display text-lg font-bold">Before and after</h2>
      <p className="text-sm text-muted-foreground">
        Compresses one of your files with the choices above, then shows it next to the original. Nothing is saved.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        {photos.length > 0 && videos.length > 0 && (
          <div className="inline-flex rounded-lg border p-0.5">
            {(["image", "video"] as const).map((k) => (
              <button
                key={k}
                type="button"
                disabled={k === "video" && !canVideo}
                onClick={() => {
                  setKind(k)
                  setRes(null)
                  setSample(0)
                }}
                className={
                  "rounded-md px-3 py-1 text-sm disabled:opacity-40 " + (kind === k ? "bg-primary text-primary-foreground" : "text-muted-foreground")
                }
              >
                {k === "image" ? "A photo" : "A video"}
              </button>
            ))}
          </div>
        )}
        <Button variant="secondary" disabled={busy || !pick || (kind === "video" && !canVideo)} onClick={() => void run()}>
          {busy ? <Loader2 className="animate-spin" /> : null}
          {res ? "Try again" : "Show me"}
        </Button>
        {res && !busy && pool.length > 1 && (
          <Button variant="ghost" onClick={another}>
            Try a different file
          </Button>
        )}
        {pick && <span className="truncate text-sm text-muted-foreground">{pick.name}</span>}
      </div>

      {busy && <p className="text-sm text-muted-foreground">{kind === "video" ? "Encoding 3 seconds, this can take a little while..." : "Compressing..."}</p>}
      {res?.error && <p className="text-sm break-words text-destructive">{res.error}</p>}

      {res && !res.error && res.before && res.after && (
        <div className="space-y-2">
          <div
            className="relative mx-auto w-full max-w-2xl overflow-hidden rounded-xl border bg-muted select-none"
            style={{ aspectRatio: `${res.w ?? 16} / ${res.h ?? 9}` }}
          >
            <img src={res.before} alt="Original" className="absolute inset-0 size-full object-contain" draggable={false} />
            <img
              src={res.after}
              alt="Smaller version"
              className="absolute inset-0 size-full object-contain"
              style={{ clipPath: `inset(0 0 0 ${pos}%)` }}
              draggable={false}
            />
            <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white shadow" style={{ left: `${pos}%` }} />
            <span className="absolute top-2 left-2 rounded bg-black/60 px-2 py-0.5 text-xs text-white">Original</span>
            <span className="absolute top-2 right-2 rounded bg-black/60 px-2 py-0.5 text-xs text-white">Smaller</span>
          </div>
          <input
            type="range"
            min={0}
            max={100}
            value={pos}
            onChange={(e) => setPos(Number(e.target.value))}
            aria-label="Drag to compare the original and the smaller version"
            className="mx-auto block w-full max-w-2xl accent-[var(--primary)]"
          />
          <p className="text-center text-sm text-muted-foreground">
            {res.kind === "image" && res.orig != null && res.new != null
              ? `This photo: ${fmt(res.orig)} → ${fmt(res.new)}. ${res.note ?? ""}`
              : res.ratio != null
                ? `This clip would end up about ${Math.round(res.ratio * 100)}% of its size. ${res.note ?? ""}`
                : (res.note ?? "")}
          </p>
        </div>
      )}
    </section>
  )
}
