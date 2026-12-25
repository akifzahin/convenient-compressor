import type { ImgFmt, MaxSide, Preset, VAudio, VCodec, VFps, VRes, VSpeed } from "@/shared/lib/store"

export interface Choices {
  preset: Preset
  imgfmt: ImgFmt
  maxside: MaxSide
  vres: VRes
  vfps: VFps
  vq: number
  vaudio: VAudio
  vcodec: VCodec
  vspeed: VSpeed
}

// One goal sets all the quality choices at once. Speed is always the graphics card when there is one.
export const GOALS: { id: string; title: string; hint: string; set: Omit<Choices, "vspeed"> }[] = [
  {
    id: "balanced",
    title: "Balanced",
    hint: "Looks the same, much smaller. Recommended.",
    set: { preset: "balanced", imgfmt: "webp", maxside: 0, vres: 1080, vfps: 0, vq: 26, vaudio: "keep", vcodec: "hevc" },
  },
  {
    id: "small",
    title: "Smallest",
    hint: "For cloud backup. A small drop in quality.",
    set: { preset: "max", imgfmt: "webp", maxside: 0, vres: 480, vfps: 30, vq: 28, vaudio: "keep", vcodec: "hevc" },
  },
  {
    id: "best",
    title: "Best quality",
    hint: "For keepsakes. Bigger files.",
    set: { preset: "high", imgfmt: "webp", maxside: 0, vres: 0, vfps: 0, vq: 22, vaudio: "keep", vcodec: "hevc" },
  },
]

// Which goal the current choices match, or null when they were changed by hand.
export function goalOf(c: Choices, gpu: boolean, photos: boolean, videos: boolean) {
  const found = GOALS.find(
    ({ set }) =>
      (!photos || (c.preset === set.preset && c.imgfmt === set.imgfmt && c.maxside === set.maxside)) &&
      (!videos ||
        (c.vres === set.vres &&
          c.vfps === set.vfps &&
          c.vq === set.vq &&
          c.vaudio === set.vaudio &&
          c.vcodec === set.vcodec &&
          c.vspeed === (gpu ? "gpu" : "cpu"))),
  )
  return found?.id ?? null
}

// The nearest built-in preset, used when HandBrake has to stand in for FFmpeg.
export function presetFor(res: VRes, quality: number) {
  if (res === 480) return "gameplay"
  if (res === 0 || res > 1080) return "keep4k"
  return quality <= 23 ? "high" : "balanced"
}
