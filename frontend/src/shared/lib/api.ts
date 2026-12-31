// Talks to the Python engine. In production the page gets its token injected by Python;
// in development (CC_DEV=1) the token is always "dev".
declare global {
  interface Window {
    __CC_TOKEN__?: string
  }
}

export type Kind = "image" | "video"

export interface Item {
  id: number
  name: string
  path: string
  size: number
  kind: Kind
  mtime?: number
}

export interface ResultItem extends Item {
  status: string // ok | warn | done | kept | skipped | error | cancelled
  msg?: string
  new_size: number | null
  new_path?: string
  copied?: boolean // put in the output folder as it was
  test_skip?: boolean // short test pieces barely shrank, so it was not compressed
}

export interface Cur {
  id: number
  name: string
  pct?: number
  testing?: boolean // trying short pieces first
  seconds?: number // time spent on this file so far
}

export interface StatusResp {
  running: boolean
  total: number
  done: number
  results: ResultItem[]
  cur: Cur | null
  paused: boolean
  card?: boolean // videos are being encoded on the graphics card
  card_failed?: boolean
  shutdown?: boolean
  recycled?: Recycled | null
}

export interface Recycled {
  ok: number
  failed: number
  msg: string
  replaced?: boolean // deleted for good, one by one, during the run
}

export interface FFInfo {
  path: string
  handbrake: string
  version: string
  x265: boolean
  av1?: boolean
  limited?: boolean // there is a graphics card, but this FFmpeg cannot use it
  fix?: boolean // ...and downloading another copy should help
  gpu?: boolean
}

export interface FFStatus {
  state: "idle" | "running" | "done" | "error"
  msg: string
  pct: number
  error: string
}

export interface EstPart {
  seconds?: number | null
  n: number
  bytes: number
  after: number
  how?: string
  error?: string
}

export interface EstStatus {
  state: string
  text: string
  done?: number
  total?: number
  result: { images: EstPart | null; videos: EstPart | null } | null
}

export interface StartResp {
  total?: number
  confirm?: string
  error?: string
}

export interface DeleteResp {
  error?: string
  results?: { id: number; ok: boolean; msg?: string }[]
}

export interface RunInfo {
  id: number
  when: string
  status: string
  total: number
  done: number
  left: number
  settings: Record<string, unknown>
}

export interface SavedSettings {
  outdir?: string
  outMode?: string
  preset?: string
  vres?: number
  vfps?: number
  vq?: number
  vaudio?: string
  maxside?: number
  vspeed?: string
  imgfmt?: string
  vcodec?: string
  protect?: boolean
  copyRest?: boolean
}

export interface HistoryRow {
  started: string
  files_in_run: string
  files_compressed: string
  before_bytes: string
  after_bytes: string
  saved_bytes: string
  saved_percent: string
  image_setting: string
  video_setting: string
}

export interface PreviewResp {
  error?: string
  kind?: Kind
  before?: string
  after?: string
  w?: number
  h?: number
  orig?: number
  new?: number
  psnr?: number
  ratio?: number | null
  note?: string
}

export interface DirList {
  error?: string
  path: string
  parent: string | null
  dirs: { name: string; path: string }[]
  media: number
  files?: { name: string; path: string; size: number; kind: Kind }[]
  more?: number
}

export async function api<T = Record<string, unknown>>(path: string, body: object = {}): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Token": window.__CC_TOKEN__ ?? "dev" },
    body: JSON.stringify(body),
  })
  return (await res.json()) as T
}

export const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))
