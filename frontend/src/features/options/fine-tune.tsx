import { useState, type ReactNode } from "react"
import { ChevronDown } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Checkbox } from "@/shared/ui/checkbox"
import { Input } from "@/shared/ui/input"
import { ChoiceCards, type Opt } from "@/shared/components/choice-cards"
import { SpeedCheck } from "@/features/options/speed-check"
import type { Item } from "@/shared/lib/api"
import { useApp, type ImgFmt, type Preset, type VCodec, type VSize, type VSpeed } from "@/shared/lib/store"
import { cn } from "@/shared/lib/utils"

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

function Row({ name, summary, open, onToggle, children }: { name: string; summary: string; open: boolean; onToggle: () => void; children: ReactNode }) {
  return (
    <div className="border-b last:border-b-0">
      <button type="button" aria-expanded={open} onClick={onToggle} className="flex min-h-14 w-full items-center gap-3 px-4 py-2 text-left hover:bg-muted/60">
        <span className="w-20 shrink-0 font-semibold">{name}</span>
        <span className="min-w-0 flex-1 text-sm text-muted-foreground">{summary}</span>
        <ChevronDown className={cn("size-4 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} />
      </button>
      {open && <div className="space-y-3 px-4 pt-1 pb-4">{children}</div>}
    </div>
  )
}

// Every detail, one row each. A row shows what is chosen now and opens when clicked.
export function FineTune({ photos, video, onBrowse }: { photos: boolean; video: Item | undefined; onBrowse: () => void }) {
  const { ff, preset, vsize, vspeed, imgfmt, vcodec, more, outMode, outDir, protect, patch } = useApp()
  const [open, setOpen] = useState("")
  const toggle = (name: string) => () => setOpen(open === name ? "" : name)
  const title = <T extends string>(list: Opt<T>[], v: T) => list.find((o) => o.value === v)?.title ?? v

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

  return (
    <div className="overflow-hidden rounded-2xl border bg-card">
      {photos && (
        <Row name="Photos" summary={`${title(PRESETS, preset)}, ${title(IMG_FORMATS, imgfmt)}`} open={open === "photos"} onToggle={toggle("photos")}>
          <ChoiceCards options={PRESETS} value={preset} onChange={(v) => patch({ preset: v })} />
          <h3 className="pt-1 font-semibold">Save photos as</h3>
          <ChoiceCards options={IMG_FORMATS} value={imgfmt} onChange={(v) => patch({ imgfmt: v })} />
        </Row>
      )}
      {video && (
        <Row
          name="Videos"
          summary={`${title(VSIZES, vsize)}, ${title(VCODECS, vcodec)}, ${title(speeds, vspeed)}`}
          open={open === "videos"}
          onToggle={toggle("videos")}
        >
          <ChoiceCards options={VSIZES} value={vsize} onChange={(v) => patch({ vsize: v })} />
          <h3 className="pt-1 font-semibold">Speed</h3>
          <ChoiceCards options={speeds} value={vspeed} onChange={(v) => patch({ vspeed: v })} />
          <SpeedCheck file={video.path} name={video.name} disabled={!ff?.path} />
          <h3 className="pt-1 font-semibold">Save videos as</h3>
          <ChoiceCards options={VCODECS} value={vcodec} onChange={(v) => patch({ vcodec: v })} />
        </Row>
      )}
      <Row
        name="Save to"
        summary={outMode === "same" ? "Next to the originals" : outDir || "Pick a folder"}
        open={open === "save"}
        onToggle={toggle("save")}
      >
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
            <Button variant="secondary" onClick={onBrowse}>
              Choose
            </Button>
          </div>
        )}
      </Row>
      <Row
        name="Extras"
        summary={protect ? "Special phone photos and HDR videos are left alone" : "Special phone photos and HDR videos are compressed too"}
        open={open === "extras"}
        onToggle={toggle("extras")}
      >
          <label className="flex items-start gap-2.5 text-sm">
            <Checkbox className="mt-0.5" checked={protect} onCheckedChange={(v) => patch({ protect: v === true })} />
            <span>
              Leave special phone photos and HDR videos alone{" "}
              <span className="text-muted-foreground">(keeps Ultra HDR, Motion Photos and Dolby Vision intact)</span>
            </span>
          </label>
            <div className="space-y-4 text-sm">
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
      </Row>
    </div>
  )
}
