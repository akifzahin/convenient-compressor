import { useEffect, useRef, useState } from "react"
import { Maximize, Pause, Play, Volume2, VolumeX, X } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Progress } from "@/shared/ui/progress"
import { api, type Kind } from "@/shared/lib/api"
import { clock } from "@/shared/lib/format"
import { useApp } from "@/shared/lib/store"

interface Media {
  url?: string
  name?: string
  kind?: Kind
  error?: string
  format?: string
}

// The browser's video with controls in the app's colours.
function Player({ src, onFail }: { src: string; onFail: () => void }) {
  const video = useRef<HTMLVideoElement>(null)
  const [playing, setPlaying] = useState(false)
  const [muted, setMuted] = useState(false)
  const [now, setNow] = useState(0)
  const [length, setLength] = useState(0)

  const toggle = () => {
    const v = video.current
    if (!v) return
    if (v.paused) void v.play()
    else v.pause()
  }

  return (
    <div className="overflow-hidden rounded-xl bg-black">
      <video
        ref={video}
        src={src}
        autoPlay
        playsInline
        muted={muted}
        onClick={toggle}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)}
        onDurationChange={(e) => setLength(e.currentTarget.duration || 0)}
        onLoadedMetadata={(e) => {
          if (!e.currentTarget.videoWidth) onFail() // sound only: the browser can't draw this picture
        }}
        onError={onFail}
        className="max-h-[65vh] w-full"
      />
      <div className="flex items-center gap-3 bg-card px-3 py-2 text-sm">
        <Button size="icon" aria-label={playing ? "Pause video" : "Play video"} onClick={toggle}>
          {playing ? <Pause /> : <Play />}
        </Button>
        <input
          type="range"
          aria-label="Position in the video"
          min={0}
          max={length || 1}
          step={0.1}
          value={now}
          onChange={(e) => {
            if (video.current) video.current.currentTime = Number(e.target.value)
            setNow(Number(e.target.value))
          }}
          className="min-w-0 flex-1 accent-[var(--primary)]"
        />
        <span className="text-muted-foreground tabular-nums">
          {clock(now)} / {clock(length)}
        </span>
        <Button variant="ghost" size="icon" aria-label={muted ? "Turn sound on" : "Turn sound off"} onClick={() => setMuted(!muted)}>
          {muted ? <VolumeX /> : <Volume2 />}
        </Button>
        <Button variant="ghost" size="icon" aria-label="Full screen" onClick={() => void video.current?.requestFullscreen()}>
          <Maximize />
        </Button>
      </div>
    </div>
  )
}

interface Copy {
  state: "working" | "ready" | "failed"
  pct?: number
  error?: string
}

function Content({ id, media }: { id: number; media: Media }) {
  const [failed, setFailed] = useState(false)
  const [still, setStill] = useState("")
  const [msg, setMsg] = useState("")
  const [copy, setCopy] = useState<Copy | null>(null)
  const asked = useRef(false)
  const working = copy?.state === "working"

  // Pictures the browser can't draw (HEIC, TIFF) are shown as a JPEG made by the engine.
  const fallback = () => {
    setFailed(true)
    void api<{ src?: string }>("/api/thumb", { id, big: true }).then((r) => setStill(r.src ?? ""))
  }
  // A video it can't play gets a temporary copy that it can.
  const convert = () => {
    if (asked.current) return
    asked.current = true
    fallback()
    void api<Copy>("/api/playable", { id, action: "start" }).then(setCopy)
  }
  useEffect(() => {
    if (!working) return
    const timer = window.setInterval(() => void api<Copy>("/api/playable", { id, action: "status" }).then(setCopy), 500)
    return () => window.clearInterval(timer)
  }, [id, working])
  // Closing the pop-up stops the work and throws the copy away.
  useEffect(
    () => () => {
      if (asked.current) void api("/api/playable", { id, action: "cancel" })
    },
    [id],
  )
  const openOutside = async () => {
    const r = await api<{ error?: string }>("/api/openfile", { id })
    setMsg(r.error ?? "")
  }

  if (media.kind === "image") {
    return <img src={failed ? still || undefined : media.url} alt={media.name} onError={failed ? undefined : fallback} className="mx-auto max-h-[72vh] rounded-xl" />
  }
  if (!failed) return <Player src={media.url ?? ""} onFail={convert} />
  const format = media.format ? `saved as ${media.format}` : "in a format"
  if (copy?.state === "ready") {
    return (
      <div className="space-y-2">
        <Player src={`${media.url}&copy=1`} onFail={() => setCopy({ state: "failed", error: "The copy wouldn't play either." })} />
        <p className="text-sm text-muted-foreground">
          This video is {format} your browser can't play, so you're watching a temporary copy. Your original is unchanged.
        </p>
      </div>
    )
  }
  return (
    <div className="space-y-3 text-center">
      {still && <img src={still} alt="" className="mx-auto max-h-80 rounded-xl" />}
      <p>This video is {format} your browser can't play.</p>
      {copy?.state === "failed" ? (
        <p className="text-sm text-destructive">{copy.error}</p>
      ) : (
        <div className="mx-auto max-w-sm space-y-1">
          <Progress value={copy?.pct || null} aria-label="Making a playable copy" />
          <p className="text-sm text-muted-foreground">Making a temporary copy to play{copy?.pct ? `: ${Math.round(copy.pct)}%` : ""}</p>
        </div>
      )}
      <Button variant="outline" onClick={() => void openOutside()}>Open in my video player</Button>
      {msg && <p className="text-sm text-destructive">{msg}</p>}
    </div>
  )
}

// The pop-up that shows a photo or plays a video. Any file name in the app opens it.
export function Viewer() {
  const id = useApp((s) => s.viewing)
  const [loaded, setLoaded] = useState<{ id: number; media: Media } | null>(null)
  const close = () => useApp.setState({ viewing: null })

  useEffect(() => {
    if (id === null) return
    let alive = true
    void api<Media>("/api/mediaurl", { id }).then((media) => alive && setLoaded({ id, media }))
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close()
    window.addEventListener("keydown", onKey)
    return () => {
      alive = false
      window.removeEventListener("keydown", onKey)
    }
  }, [id])

  if (id === null) return null
  const media = loaded && loaded.id === id ? loaded.media : null
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={media?.name ?? "File viewer"}
      onClick={(e) => e.target === e.currentTarget && close()}
    >
      <div className="w-full max-w-4xl space-y-3 rounded-2xl border bg-card p-4 shadow-2xl">
        <div className="flex items-center gap-3">
          <h2 className="display min-w-0 flex-1 truncate font-bold">{media?.name}</h2>
          <Button variant="ghost" size="icon" aria-label="Close" onClick={close}>
            <X />
          </Button>
        </div>
        {media?.error && <p className="text-sm text-destructive">{media.error}</p>}
        {media?.url && <Content key={id} id={id} media={media} />}
      </div>
    </div>
  )
}
