import { create } from "zustand"
import type { FFInfo, Item, ResultItem } from "@/shared/lib/api"

export type Step =
  | "welcome"
  | "setup"
  | "select"
  | "report"
  | "options"
  | "progress"
  | "results"
  | "history"
  | "speed"
  | "settings"
export type Preset = "balanced" | "max" | "high" | "archive"
export type VSize = "gameplay" | "balanced" | "high" | "keep4k"
export type VSpeed = "gpu" | "cpu" | "slow"
export type ImgFmt = "webp" | "jpeg"
export type VCodec = "hevc" | "h264"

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

interface AppState {
  step: Step
  afterSetup: Step
  returnTo: Step
  setupDone: boolean
  stopped: boolean
  ff: FFInfo | null
  folders: string[]
  files: string[]
  recursive: boolean
  items: Record<number, Item>
  allItems: Record<number, Item>
  scope: string
  preset: Preset
  vsize: VSize
  vspeed: VSpeed
  imgfmt: ImgFmt
  vcodec: VCodec
  more: MoreOpts
  outMode: "same" | "other"
  outDir: string
  protect: boolean
  results: Record<number, ResultItem>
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
  stopped: false,
  ff: null,
  folders: [],
  files: [],
  recursive: true,
  items: {},
  allItems: {},
  scope: "",
  preset: "balanced",
  vsize: "gameplay",
  vspeed: "cpu",
  imgfmt: "webp",
  vcodec: "hevc",
  more: DEFAULT_MORE,
  outMode: "same",
  outDir: "",
  protect: true,
  results: {},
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
      since: 0,
      total: 0,
      outDirUsed: "",
    }),
}))
