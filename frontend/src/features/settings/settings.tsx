import { useEffect, useState } from "react"
import { Button } from "@/shared/ui/button"
import { Card, CardContent } from "@/shared/ui/card"
import { Checkbox } from "@/shared/ui/checkbox"
import { Input } from "@/shared/ui/input"
import { ChoiceCards, type Opt } from "@/shared/components/choice-cards"
import { FolderBrowser } from "@/shared/components/folder-browser"
import { api, type FFInfo } from "@/shared/lib/api"
import { useApp, type ImgFmt, type VCodec } from "@/shared/lib/store"
import { useTheme } from "@/shared/hooks/use-theme"

const IMG: Opt<ImgFmt>[] = [
  { value: "webp", title: "WebP", hint: "Smallest" },
  { value: "jpeg", title: "JPEG", hint: "Opens everywhere" },
]
const VID: Opt<VCodec>[] = [
  { value: "hevc", title: "H.265 (HEVC)", hint: "Smallest" },
  { value: "h264", title: "H.264", hint: "Opens everywhere" },
]
const OUT: Opt<"same" | "other">[] = [
  { value: "same", title: "Next to the originals", hint: "Easy to find" },
  { value: "other", title: "A folder I pick", hint: "Keeps things tidy" },
]

export function Settings() {
  const { imgfmt, vcodec, outMode, outDir, protect, ff, returnTo, patch } = useApp()
  const { theme, toggle } = useTheme()
  const [browse, setBrowse] = useState(false)
  const [msg, setMsg] = useState("")
  const [path, setPath] = useState("")
  const [ffMsg, setFfMsg] = useState("")

  useEffect(() => {
    void api<FFInfo>("/api/ffinfo", { gpu: true }).then((f) => patch({ ff: f }))
  }, [patch])

  const save = async () => {
    const r = await api<{ error?: string }>("/api/settings", { set: { imgfmt, vcodec, outMode, outdir: outDir, protect } })
    setMsg(r.error ?? "Saved. These are your starting choices next time.")
  }

  const useFile = async () => {
    const r = await api<{ error?: string }>("/api/ffsetpath", { path })
    if (r.error) {
      setFfMsg(r.error)
      return
    }
    const f = await api<FFInfo>("/api/ffinfo", { gpu: true })
    patch({ ff: f })
    setFfMsg("Using that FFmpeg.")
  }

  const openFolder = async (which: "/api/openreports" | "/api/openlogs") => {
    const r = await api<{ path?: string }>(which)
    if (r.path && !navigator.userAgent.includes("Windows")) setMsg("Folder: " + r.path)
  }

  return (
    <div className="max-w-3xl">
      <h1 className="display text-4xl font-extrabold tracking-tight sm:text-5xl">Settings</h1>
      <Card className="mt-6">
        <CardContent className="space-y-8">
          <section className="space-y-3">
            <h2 className="display text-xl font-bold">Starting choices</h2>
            <h3 className="font-semibold">Save photos as</h3>
            <ChoiceCards options={IMG} value={imgfmt} onChange={(v) => patch({ imgfmt: v })} />
            <h3 className="pt-1 font-semibold">Save videos as</h3>
            <ChoiceCards options={VID} value={vcodec} onChange={(v) => patch({ vcodec: v })} />
            <h3 className="pt-1 font-semibold">Where the smaller copies go</h3>
            <ChoiceCards options={OUT} value={outMode} onChange={(v) => patch({ outMode: v })} />
            {outMode === "other" && (
              <div className="flex gap-2">
                <Input value={outDir} onChange={(e) => patch({ outDir: e.target.value })} placeholder="Folder for the smaller copies" />
                <Button variant="secondary" onClick={() => setBrowse(true)}>
                  Choose
                </Button>
              </div>
            )}
            <label className="flex items-center gap-2 text-sm">
              <Checkbox checked={protect} onCheckedChange={(v) => patch({ protect: v === true })} />
              Leave special phone photos and HDR videos alone
            </label>
            <div className="flex items-center gap-3">
              <Button onClick={() => void save()}>Save these</Button>
              <span className="text-sm text-muted-foreground">{msg}</span>
            </div>
          </section>

          <section className="space-y-3">
            <h2 className="display text-xl font-bold">Video tool (FFmpeg)</h2>
            <p className="text-sm text-muted-foreground">
              {ff?.path ? `Using ${ff.path} (version ${ff.version}).` : "Not found yet. It is downloaded automatically when you add videos."}
            </p>
            <div className="flex gap-2">
              <Input value={path} onChange={(e) => setPath(e.target.value)} placeholder="Use a different ffmpeg.exe (paste its path or folder)" />
              <Button variant="secondary" disabled={!path.trim()} onClick={() => void useFile()}>
                Use this
              </Button>
            </div>
            {ffMsg && <p className="text-sm text-muted-foreground">{ffMsg}</p>}
          </section>

          <section className="space-y-3">
            <h2 className="display text-xl font-bold">Look and files</h2>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" onClick={toggle}>
                Switch to {theme === "dark" ? "light" : "dark"} mode
              </Button>
              <Button variant="outline" onClick={() => void openFolder("/api/openreports")}>
                Open the reports folder
              </Button>
              <Button variant="outline" onClick={() => void openFolder("/api/openlogs")}>
                Open the log folder
              </Button>
            </div>
          </section>
        </CardContent>
      </Card>
      <div className="mt-6">
        <Button variant="ghost" onClick={() => patch({ step: returnTo })}>
          Back
        </Button>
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
