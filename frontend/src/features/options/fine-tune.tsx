import { fmt } from "@/shared/lib/format"
import { useState, type ReactNode } from "react"
import { ChevronDown } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Checkbox } from "@/shared/ui/checkbox"
import { Input } from "@/shared/ui/input"
import { ChoiceCards, type Opt } from "@/shared/components/choice-cards"
import { useApp, type ImgFmt, type MaxSide, type Preset, type VAudio, type VCodec, type VFps, type VRes, type VSpeed } from "@/shared/lib/store"
import { cn } from "@/shared/lib/utils"
import { FullFFmpeg } from "@/features/options/full-ffmpeg"

const PRESETS: Opt<Preset>[] = [
  { value: "balanced", title: "Recommended", hint: "Looks identical, much smaller" },
  { value: "max", title: "Smallest", hint: "Tiny files, tiny quality drop" },
  { value: "high", title: "Best quality", hint: "Extra safe, bigger files" },
  { value: "archive", title: "Lossless", hint: "Pixel-perfect copy" },
]

const IMG_FORMATS: Opt<ImgFmt>[] = [
  { value: "webp", title: "WebP", hint: "Smallest. Google Photos and most apps open it" },
  { value: "jpeg", title: "JPEG", hint: "Opens everywhere, a bit bigger" },
]

const VCODECS: Opt<VCodec>[] = [
  { value: "hevc", title: "H.265 (HEVC)", hint: "Smallest. Modern phones and PCs" },
  { value: "h264", title: "H.264", hint: "Opens everywhere, bigger files" },
  { value: "av1", title: "AV1", hint: "Newest and very small. Older devices can't play it" },
]

const RESOLUTIONS: [VRes, string][] = [
  [0, "Original"],
  [2160, "4K"],
  [1440, "1440p"],
  [1080, "1080p"],
  [720, "720p"],
  [480, "480p"],
]
const FRAME_RATES: [VFps, string][] = [
  [0, "Original"],
  [60, "Up to 60 fps"],
  [30, "Up to 30 fps"],
]
const AUDIO: [VAudio, string][] = [
  ["keep", "Keep as it is"],
  ["small", "Make it smaller"],
  ["remove", "Remove the sound"],
]
const PHOTO_SIZES: [MaxSide, string][] = [
  [0, "Original size"],
  [4096, "Longest side up to 4096 px"],
  [2560, "Longest side up to 2560 px"],
  [1920, "Longest side up to 1920 px"],
]
// The slider runs from smaller (left) to better (right); the encoder's number runs the other way.
const WORST = 32
const BEST = 18
const qualityWord = (q: number) => (q <= 21 ? "Excellent" : q <= 23 ? "High" : q <= 27 ? "Good" : q <= 29 ? "Fair" : "Low")

function Pick<T extends string | number>({ label, list, value, onChange }: { label: string; list: [T, string][]; value: T; onChange: (v: T) => void }) {
  return (
    <label className="flex flex-wrap items-center justify-between gap-2 text-sm">
      <span className="font-semibold">{label}</span>
      <select
        className="rounded-md border bg-background px-2 py-1.5"
        value={value}
        onChange={(e) => {
          const hit = list.find(([v]) => String(v) === e.target.value)
          if (hit) onChange(hit[0])
        }}
      >
        {list.map(([v, text]) => (
          <option key={v} value={v}>
            {text}
          </option>
        ))}
      </select>
    </label>
  )
}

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
export function FineTune({
  photos,
  videos,
  videoEst,
  onBrowse,
}: {
  photos: boolean
  videos: boolean
  videoEst: { crf: number; before: number; after: number } | null
  onBrowse: () => void
}) {
  const { ff, preset, vres, vfps, vq, vaudio, maxside, vspeed, imgfmt, vcodec, more, outMode, outDir, protect, copyRest, skipEff, skipTest, hdrFound, patch } = useApp()
  const [open, setOpen] = useState("")
  const toggle = (name: string) => () => setOpen(open === name ? "" : name)
  const title = <T extends string>(list: Opt<T>[], v: T) => list.find((o) => o.value === v)?.title ?? v
  const text = <T,>(list: [T, string][], v: T) => list.find(([x]) => x === v)?.[1] ?? String(v)

  const speeds: Opt<VSpeed>[] = [
    {
      value: "gpu",
      title: "Fast",
      hint: ff?.gpu ? "Uses your graphics card" : ff?.gpu === undefined ? "Checking your graphics card..." : ff.limited ? "Needs a different FFmpeg (button below)" : "Needs a graphics card (not found)",
      disabled: !ff?.gpu,
    },
    { value: "cpu", title: "Smaller files", hint: "Processor, medium speed" },
    { value: "slow", title: "Smallest files", hint: "Processor, slow, best for archiving" },
  ]
  const codecs = VCODECS.map((c) => (c.value === "av1" && !ff?.av1 ? { ...c, hint: "Needs the full version of FFmpeg", disabled: true } : c))

  // Follows the slider at once: 6 steps of this number is about half or double the size. A real test follows.
  const videoSize = videoEst ? Math.min(videoEst.before, videoEst.after * 2 ** ((videoEst.crf - vq) / 6)) : null
  const protectBox = (what: string) => (
    <label className="flex items-start gap-2.5 text-sm">
      <Checkbox className="mt-0.5" checked={protect} onCheckedChange={(v) => patch({ protect: v === true })} />
      <span>{what}</span>
    </label>
  )

  return (
    <div className="overflow-hidden rounded-2xl border bg-card">
      {photos && (
        <Row
          name="Photos"
          summary={`${title(PRESETS, preset)}, ${title(IMG_FORMATS, imgfmt)}, ${text(PHOTO_SIZES, maxside).toLowerCase()}`}
          open={open === "photos"}
          onToggle={toggle("photos")}
        >
          <ChoiceCards options={PRESETS} value={preset} onChange={(v) => patch({ preset: v })} />
          <h3 className="pt-1 font-semibold">Save photos as</h3>
          <ChoiceCards options={IMG_FORMATS} value={imgfmt} onChange={(v) => patch({ imgfmt: v })} />
          <Pick label="Photo size" list={PHOTO_SIZES} value={maxside} onChange={(v) => patch({ maxside: v })} />
          <Pick
            label="Date, camera and location"
            list={[
              ["keep", "Keep everything"],
              ["gps", "Remove the location only"],
              ["all", "Remove all details"],
            ]}
            value={more.meta}
            onChange={(v) => patch({ more: { ...more, meta: v } })}
          />
          {protectBox("Skip Ultra HDR and Motion Photos, so their glow and motion are not lost")}
        </Row>
      )}
      {videos && (
        <Row
          name="Videos"
          summary={`${text(RESOLUTIONS, vres)}, ${qualityWord(vq).toLowerCase()} quality, ${title(VCODECS, vcodec)}, ${title(speeds, vspeed)}`}
          open={open === "videos"}
          onToggle={toggle("videos")}
        >
          <Pick label="Resolution" list={RESOLUTIONS} value={vres} onChange={(v) => patch({ vres: v })} />
          <Pick label="Frame rate" list={FRAME_RATES} value={vfps} onChange={(v) => patch({ vfps: v })} />
          <label className="block text-sm">
            <span className="flex justify-between">
              <span className="font-semibold">Quality</span>
              <span className="text-muted-foreground">{qualityWord(vq)}</span>
            </span>
            <input
              type="range"
              min={0}
              max={WORST - BEST}
              value={WORST - vq}
              onChange={(e) => patch({ vq: WORST - Number(e.target.value) })}
              className="mt-1 block w-full accent-[var(--primary)]"
            />
            <span className="flex justify-between text-xs text-muted-foreground">
              <span>Smaller file</span>
              <span>Better picture</span>
            </span>
          </label>
          <p className="text-sm" aria-live="polite">
            {videoEst && videoSize !== null ? (
              <>
                Videos would come to about <span className="font-semibold text-data">{fmt(videoSize)}</span> (now {fmt(videoEst.before)}).
              </>
            ) : (
              <span className="text-muted-foreground">Working out the size...</span>
            )}
          </p>
          <Pick label="Sound" list={AUDIO} value={vaudio} onChange={(v) => patch({ vaudio: v })} />
          <h3 className="pt-1 font-semibold">Save videos as</h3>
          <ChoiceCards options={codecs} value={vcodec} onChange={(v) => patch({ vcodec: v })} />
          {ff?.path && (ff.av1 === false || ff.limited) && <FullFFmpeg />}
          <h3 className="pt-1 font-semibold">Speed</h3>
          <ChoiceCards options={speeds} value={vspeed} onChange={(v) => patch({ vspeed: v })} />
          {hdrFound !== 0 &&
            protectBox(
              hdrFound > 0
                ? `Skip the ${hdrFound.toLocaleString()} HDR video${hdrFound === 1 ? "" : "s"}, so their colours are not washed out`
                : "Skip HDR videos, so their colours are not washed out",
            )}
          <details>
            <summary className="cursor-pointer text-sm text-muted-foreground">Advanced</summary>
            <label className="mt-2 flex items-start gap-2.5 text-sm">
              <Checkbox className="mt-0.5" checked={skipEff} onCheckedChange={(v) => patch({ skipEff: v === true })} />
              <span>Skip videos that are already small for their length</span>
            </label>
            <label className="mt-2 flex items-start gap-2.5 text-sm">
              <Checkbox className="mt-0.5" checked={skipTest} onCheckedChange={(v) => patch({ skipTest: v === true })} />
              <span>Try short pieces first and skip videos that would barely shrink</span>
            </label>
          </details>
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
        {outMode === "other" && (
          <label className="flex items-start gap-2.5 text-sm">
            <Checkbox className="mt-0.5" checked={copyRest} onCheckedChange={(v) => patch({ copyRest: v === true })} />
            <span>Copy the files that aren't compressed there too, so the folder is complete</span>
          </label>
        )}
      </Row>
    </div>
  )
}
