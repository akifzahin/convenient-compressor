import type { ImgFmt, Preset, VCodec, VSize, VSpeed } from "@/shared/lib/store"

export interface Choices {
  preset: Preset
  imgfmt: ImgFmt
  vsize: VSize
  vcodec: VCodec
  vspeed: VSpeed
}

// One goal sets all the quality choices at once. Speed is always the graphics card when there is one.
export const GOALS: { id: string; title: string; hint: string; set: Omit<Choices, "vspeed"> }[] = [
  {
    id: "balanced",
    title: "Balanced",
    hint: "Looks the same, much smaller. Recommended.",
    set: { preset: "balanced", imgfmt: "webp", vsize: "balanced", vcodec: "hevc" },
  },
  {
    id: "small",
    title: "Smallest",
    hint: "For cloud backup. A small drop in quality.",
    set: { preset: "max", imgfmt: "webp", vsize: "gameplay", vcodec: "hevc" },
  },
  {
    id: "best",
    title: "Best quality",
    hint: "For keepsakes. Bigger files.",
    set: { preset: "high", imgfmt: "webp", vsize: "keep4k", vcodec: "hevc" },
  },
]

// Which goal the current choices match, or null when they were changed by hand.
export function goalOf(c: Choices, gpu: boolean, photos: boolean, videos: boolean) {
  const found = GOALS.find(
    (g) =>
      (!photos || (c.preset === g.set.preset && c.imgfmt === g.set.imgfmt)) &&
      (!videos || (c.vsize === g.set.vsize && c.vcodec === g.set.vcodec && c.vspeed === (gpu ? "gpu" : "cpu"))),
  )
  return found?.id ?? null
}
