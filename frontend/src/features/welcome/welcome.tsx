import { useEffect, useState } from "react"
import { FolderOpen, Gauge, ShieldCheck } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { SqueezeBar } from "@/shared/components/squeeze-bar"
import { api, type RunInfo, type SavedSettings } from "@/shared/lib/api"
import { scanAndRoute } from "@/features/select/scan"
import { useApp, type ImgFmt, type Preset, type VCodec, type VSize, type VSpeed } from "@/shared/lib/store"

const GB = 1024 ** 3

const POINTS = [
  { icon: FolderOpen, text: "Pick your photos, screenshots and videos." },
  { icon: Gauge, text: "See roughly how much space you'll save." },
  { icon: ShieldCheck, text: "Get smaller copies. Your originals stay safe until you say so." },
]

const strs = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [])

export function Welcome() {
  const { patch } = useApp()
  const [run, setRun] = useState<RunInfo | null>(null)
  const [msg, setMsg] = useState("")
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    void (async () => {
      const [last, saved] = await Promise.all([
        api<{ run: RunInfo | null }>("/api/lastrun"),
        api<{ settings?: SavedSettings }>("/api/settings"),
      ])
      const s = saved.settings
      if (s) {
        patch({
          ...(s.preset ? { preset: s.preset as Preset } : {}),
          ...(s.vsize ? { vsize: s.vsize as VSize } : {}),
          ...(s.imgfmt ? { imgfmt: s.imgfmt as ImgFmt } : {}),
          ...(s.vcodec ? { vcodec: s.vcodec as VCodec } : {}),
          ...(s.outMode === "same" || s.outMode === "other" ? { outMode: s.outMode } : {}),
          ...(typeof s.outdir === "string" ? { outDir: s.outdir } : {}),
          ...(typeof s.protect === "boolean" ? { protect: s.protect } : {}),
        })
      }
      // Only runs started from this interface carry what is needed to pick them up again.
      if (last.run && last.run.settings && last.run.settings["react"] === true) setRun(last.run)
    })()
  }, [patch])

  const resume = async () => {
    if (!run) return
    const st = run.settings
    setBusy(true)
    setMsg("Looking at your files again...")
    patch({
      folders: strs(st["folders"]),
      files: strs(st["files"]),
      recursive: st["recursive"] !== false,
      ...(typeof st["preset"] === "string" ? { preset: st["preset"] as Preset } : {}),
      ...(typeof st["vsize"] === "string" ? { vsize: st["vsize"] as VSize } : {}),
      ...(typeof st["vspeed"] === "string" ? { vspeed: st["vspeed"] as VSpeed } : {}),
      ...(typeof st["imgfmt"] === "string" ? { imgfmt: st["imgfmt"] as ImgFmt } : {}),
      ...(typeof st["vcodec"] === "string" ? { vcodec: st["vcodec"] as VCodec } : {}),
      outMode: st["outMode"] === "other" ? "other" : "same",
      outDir: typeof st["outDir"] === "string" ? st["outDir"] : "",
      protect: st["protect"] !== false,
    })
    const err = await scanAndRoute()
    setBusy(false)
    setMsg(err)
  }

  const dismiss = async () => {
    if (run) await api("/api/dismissrun", { id: run.id })
    setRun(null)
  }

  return (
    <div className="grid items-center gap-12 py-6 lg:grid-cols-[1.15fr_1fr]">
      <div>
        <h1 className="display text-5xl leading-[0.95] font-extrabold tracking-tight sm:text-7xl">Make your media smaller.</h1>
        <p className="mt-6 max-w-md text-lg text-muted-foreground">
          Screenshots, phone photos and videos shrink a lot with no visible loss. Everything runs on your own computer.
        </p>
        <Button size="lg" className="mt-9 px-9" onClick={() => patch({ step: "select" })}>
          Start
        </Button>

        {run && (
          <div className="mt-8 max-w-md rounded-xl border bg-card p-4">
            <div className="font-semibold">Pick up where you left off?</div>
            <p className="mt-1 text-sm text-muted-foreground">
              Your last run ({run.when}) {run.status === "cancelled" ? "was stopped" : "was interrupted"}: {run.done} of {run.total} files
              were finished, {run.left} are left. Finished files are skipped automatically.
            </p>
            <div className="mt-3 flex gap-2">
              <Button size="sm" disabled={busy} onClick={() => void resume()}>
                Resume
              </Button>
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => void dismiss()}>
                No thanks
              </Button>
            </div>
            {msg && <p className="mt-2 text-sm text-muted-foreground">{msg}</p>}
          </div>
        )}
      </div>

      <div className="space-y-6">
        <div className="rounded-2xl border bg-card p-6">
          <p className="mb-4 text-sm text-muted-foreground">An example run</p>
          <SqueezeBar before={70 * GB} after={25 * GB} />
        </div>
        <ul className="space-y-3">
          {POINTS.map(({ icon: Icon, text }) => (
            <li key={text} className="flex items-center gap-3">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                <Icon className="size-5" />
              </span>
              {text}
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
