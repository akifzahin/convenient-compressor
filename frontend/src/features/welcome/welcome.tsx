import { useEffect, useState } from "react"
import { ArrowRight, Eye, Images, Lock, ShieldCheck } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { api, type FFInfo, type Item, type RunInfo, type SavedSettings, type StartResp } from "@/shared/lib/api"
import { ScanPanel } from "@/shared/components/scan-panel"
import { scanAndRoute } from "@/features/select/scan"
import { DEFAULT_OPTS, useApp, type ImgFmt, type Preset, type VCodec, type VSpeed, type MaxSide, type VAudio, type VFps, type VRes } from "@/shared/lib/store"
import { ExampleRun } from "./example-run"

const POINTS = [
  { icon: Lock, title: "Nothing leaves your PC", text: "No uploads and no account. Everything runs on your own computer." },
  { icon: ShieldCheck, title: "Originals stay safe", text: "You get smaller copies. Originals are only touched when you say so." },
  { icon: Eye, title: "See the savings first", text: "Preview the size and the quality before anything is compressed." },
  { icon: Images, title: "Photos, screenshots, videos", text: "Screen captures, phone photos, videos and HDR pictures are all handled." },
]

// What a run saves so it can be carried on.
interface Again {
  preset: string
  vpreset: string
  video: unknown
  opts: Record<string, unknown>
}

const strs = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [])

// The detailed video and photo choices saved by the last run.
function videoChoices(saved: Record<string, unknown>) {
  const out: Record<string, unknown> = {}
  for (const k of ["vres", "vfps", "vq", "maxside"]) if (typeof saved[k] === "number") out[k] = saved[k]
  if (typeof saved["vaudio"] === "string") out["vaudio"] = saved["vaudio"]
  return out as Partial<{ vres: VRes; vfps: VFps; vq: number; vaudio: VAudio; maxside: MaxSide }>
}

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
          ...videoChoices(s as Record<string, unknown>),
          ...(s.imgfmt ? { imgfmt: s.imgfmt as ImgFmt } : {}),
          ...(s.vcodec ? { vcodec: s.vcodec as VCodec } : {}),
          ...(s.outMode === "same" || s.outMode === "other" ? { outMode: s.outMode } : {}),
          ...(typeof s.outdir === "string" ? { outDir: s.outdir } : {}),
          ...(typeof s.protect === "boolean" ? { protect: s.protect } : {}),
          ...(typeof s.copyRest === "boolean" ? { copyRest: s.copyRest } : {}),
        })
      }
      // Only runs started from this interface carry what is needed to pick them up again.
      if (last.run && last.run.settings && last.run.settings["react"] === true) setRun(last.run)
    })()
  }, [patch])

  // If the video tool can't use the graphics card, get one that can before going on.
  const start = async () => {
    setBusy(true)
    try {
      const ff = await api<FFInfo>("/api/ffinfo", { gpu: true })
      patch({ ff, vspeed: ff.gpu ? "gpu" : "cpu" })
      patch(ff.fix ? { step: "setup", afterSetup: "select" } : { step: "select" })
    } catch {
      patch({ step: "select" })
    }
    setBusy(false)
  }

  const resume = async () => {
    if (!run) return
    const st = run.settings
    setBusy(true)
    setMsg("Picking up where you left off...")
    patch({
      folders: strs(st["folders"]),
      files: strs(st["files"]),
      recursive: st["recursive"] !== false,
      ...(typeof st["preset"] === "string" ? { preset: st["preset"] as Preset } : {}),
      ...videoChoices(st),
      ...(typeof st["vspeed"] === "string" ? { vspeed: st["vspeed"] as VSpeed } : {}),
      ...(typeof st["imgfmt"] === "string" ? { imgfmt: st["imgfmt"] as ImgFmt } : {}),
      ...(typeof st["vcodec"] === "string" ? { vcodec: st["vcodec"] as VCodec } : {}),
      outMode: st["outMode"] === "other" ? "other" : "same",
      outDir: typeof st["outdir"] === "string" ? st["outdir"] : "",
      protect: st["protect"] !== false,
      copyRest: st["copyRest"] !== false,
    })
    // With the saved file list it carries straight on. Without one, it scans and shows the report.
    const again = st["resume"] as Again | undefined
    const list = again ? (await api<{ items?: Item[] }>("/api/restore", { id: run.id })).items ?? [] : []
    let ready = list.length > 0
    if (ready) {
      const ff = await api<FFInfo>("/api/ffinfo", { gpu: true })
      patch({ ff })
      ready = !!ff.path || !list.some((i) => i.kind === "video")
    }
    setMsg(ready && again ? await carryOn(st, again, list) : await scanAndRoute())
    setBusy(false)
  }

  // Starts compressing with the same choices. Finished files are skipped by the engine.
  const carryOn = async (st: Record<string, unknown>, again: Again, list: Item[]) => {
    const { folders } = useApp.getState()
    const warnings = [
      again.opts["replace"] === true ? "Originals will be DELETED FOR GOOD as their copies are checked." : "",
      again.opts["recycle"] === true ? "Originals will be moved to the Recycle Bin when it finishes." : "",
      again.opts["after"] === "shutdown" ? "The PC will shut down when it finishes." : "",
    ].filter(Boolean)
    if (warnings.length && !window.confirm(warnings.join("\n") + "\n\nCarry on?")) return ""
    const outdir = st["outMode"] === "other" && typeof st["outdir"] === "string" ? st["outdir"] : ""
    const ids = list.map((i) => i.id)
    const body = { ...again, opts: { ...DEFAULT_OPTS, ...again.opts }, ids, outdir, roots: folders, settings: st, force: false }
    let r = await api<StartResp>("/api/start", body)
    if (r.confirm) {
      if (!window.confirm(r.confirm + "\n\nGo ahead anyway?")) return ""
      r = await api<StartResp>("/api/start", { ...body, force: true })
    }
    if (r.error) return r.error
    const items = Object.fromEntries(list.map((i) => [i.id, i]))
    patch({ step: "progress", items, allItems: items, scope: "", lastStart: body, earlier: {}, recycled: null, results: {}, since: 0, total: r.total ?? ids.length, startedAt: Date.now(), outDirUsed: outdir })
    return ""
  }

  const dismiss = async () => {
    if (run) await api("/api/dismissrun", { id: run.id })
    setRun(null)
  }

  return (
    <div className="py-6">
      <div className="grid items-center gap-12 lg:grid-cols-[1.15fr_1fr]">
        <div>
          <h1 className="display text-5xl leading-[0.95] font-extrabold tracking-tight sm:text-7xl">
            Make your media <span className="press-word">smaller.</span>
          </h1>
          <p className="mt-6 max-w-md text-lg text-muted-foreground">
            Screenshots, phone photos and videos shrink a lot with no visible loss. Everything runs on your own computer.
          </p>
          <Button
            size="lg"
            className="group mt-9 h-14 gap-3 rounded-xl px-10 text-lg font-semibold shadow-lg shadow-primary/30"
            disabled={busy}
            onClick={() => void start()}
          >
            Start
            <ArrowRight className="size-5 transition-transform group-hover:translate-x-1" />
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
              <ScanPanel />
              {msg && <p className="mt-2 text-sm text-muted-foreground">{msg}</p>}
            </div>
          )}
        </div>

        <ExampleRun />
      </div>

      <ul className="mt-12 grid gap-3 sm:grid-cols-2">
        {POINTS.map(({ icon: Icon, title, text }) => (
          <li key={title} className="flex items-start gap-3 rounded-xl border bg-card p-4">
            <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-data/15 text-data">
              <Icon className="size-5" />
            </span>
            <div>
              <div className="font-semibold">{title}</div>
              <p className="text-sm text-muted-foreground">{text}</p>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}