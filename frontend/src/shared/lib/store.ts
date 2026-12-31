import { create } from "zustand"
import type { FFInfo, Item, Recycled, ResultItem } from "@/shared/lib/api"

export type Step =
  | "welcome"
  | "setup"
  | "select"
  | "report"
  | "options"
  | "progress"
  | "results"
export type Preset = "balanced" | "max" | "high" | "archive"
export type VRes = 0 | 480 | 720 | 1080 | 1440 | 2160 // 0 keeps the original
export type VFps = 0 | 30 | 60
export type VAudio = "keep" | "small" | "remove"
export type MaxSide = 0 | 1920 | 2560 | 4096
export type VSpeed = "gpu" | "cpu" | "slow"
export type ImgFmt = "webp" | "jpeg"
export type VCodec = "hevc" | "h264" | "av1"

// The detailed engine options. The simple flow uses these defaults; "More options" changes a few of them.
export const DEFAULT_OPTS = {
  protect: true,
  min_img_kb: 0,
  skip_hevc: false,
  min_vmbps: 0,
  meta: "keep",
  gpu: false,
  vmode: "cpu",
  after: "none",
  effort: 5,
  workers: 0,
}

export interface MoreOpts {
  min_img_kb: number
  skip_hevc: boolean
  meta: "keep" | "gps" | "all"
  after: "none" | "sleep" | "shutdown"
}

export const DEFAULT_MORE: MoreOpts = { min_img_kb: 0, skip_hevc: false, meta: "keep", after: "none" }

export interface ScanProgress {
  images: number
  videos: number
  bytes: number
  folder: string
  status: string
  elapsed: number
}

interface AppState {
  step: Step
  afterSetup: Step
  returnTo: Step
  setupDone: boolean
  ff: FFInfo | null
  folders: string[]
  files: string[]
  recursive: boolean
  items: Record<number, Item>
  allItems: Record<number, Item>
  scope: string
  scan: ScanProgress | null
  scanNote: string
  preset: Preset
  vres: VRes
  vfps: VFps
  vq: number // encoder quality number: lower is better and bigger
  vaudio: VAudio
  maxside: MaxSide
  recycle: boolean
  replace: boolean // delete each original for good once its copy is checked
  skipEff: boolean // leave videos that are already small for their length
  stopAfter: number // hours, 0 = run until done
  skipTest: boolean // try short pieces first and leave videos that would barely shrink
  lastStart: Record<string, unknown> | null // what the last run was started with, for "Compress anyway"
  earlier: Record<number, ResultItem> // results of the runs before a "Compress anyway"
  vspeed: VSpeed
  imgfmt: ImgFmt
  vcodec: VCodec
  more: MoreOpts
  outMode: "same" | "other"
  outDir: string
  protect: boolean
  copyRest: boolean // with an output folder: copy the files that were not compressed there too
  hdrFound: number // HDR videos seen by the report check, -1 while unknown
  results: Record<number, ResultItem>
  viewing: number | null // the file open in the viewer
  recycled: Recycled | null
  since: number
  total: number
  startedAt: number
  outDirUsed: string
  patch: (p: Partial<AppState>) => void
  reset: () => void
}

export const useApp = create<AppState>()((set) => ({
  step: "welcome",
  afterSetup: "report",
  returnTo: "welcome",
  setupDone: false,
  ff: null,
  folders: [],
  files: [],
  recursive: true,
  items: {},
  allItems: {},
  scope: "",
  scan: null,
  scanNote: "",
  preset: "balanced",
  vres: 1080,
  vfps: 0,
  vq: 26,
  vaudio: "keep",
  maxside: 0,
  recycle: false,
  replace: false,
  skipEff: true,
  stopAfter: 0,
  skipTest: true,
  lastStart: null,
  earlier: {},
  vspeed: "cpu",
  imgfmt: "webp",
  vcodec: "hevc",
  more: DEFAULT_MORE,
  outMode: "same",
  outDir: "",
  protect: true,
  copyRest: true,
  hdrFound: -1,
  results: {},
  viewing: null,
  recycled: null,
  since: 0,
  total: 0,
  startedAt: 0,
  outDirUsed: "",
  patch: (p) => set(p),
  reset: () =>
    set({
      step: "select",
      folders: [],
      files: [],
      items: {},
      allItems: {},
      scope: "",
      results: {},
      earlier: {},
      since: 0,
      total: 0,
      outDirUsed: "",
    }),
}))

// Opens a scanned file in the in-app viewer.
export const view = (id: number) => useApp.setState({ viewing: id })

// Keeps your place and your picks when the page is reloaded. It lives in this browser tab only.
const SAVE_KEY = "cc-state-v1"
const SAVED = [
  "step", "afterSetup", "returnTo", "setupDone", "folders", "files", "recursive", "scanNote", "items", "allItems", "scope",
  "preset", "vres", "vfps", "vq", "vaudio", "maxside", "vspeed", "imgfmt", "vcodec", "more", "outMode", "outDir", "protect", "copyRest", "hdrFound", "skipEff", "stopAfter", "results",
  "skipTest", "lastStart", "earlier",
  "since", "total", "recycled", "startedAt", "outDirUsed",
] as const

try {
  const raw = sessionStorage.getItem(SAVE_KEY)
  if (raw) useApp.setState(JSON.parse(raw) as never)
} catch {
  // A broken or blocked store just means a fresh start.
}

let saveTimer = 0
useApp.subscribe((state) => {
  window.clearTimeout(saveTimer)
  saveTimer = window.setTimeout(() => {
    try {
      const out: Record<string, unknown> = {}
      // A very large library does not fit in browser storage, and trying costs time on every change.
      // Then only the picked folders are kept, and a reload starts at Select.
      const huge = Object.keys(state.allItems).length > 5000
      for (const k of SAVED) out[k] = state[k]
      if (huge) Object.assign(out, { items: {}, allItems: {}, results: {}, step: "select" })
      sessionStorage.setItem(SAVE_KEY, JSON.stringify(out))
    } catch {
      // Too big or blocked: skip saving.
    }
  }, 300)
})
