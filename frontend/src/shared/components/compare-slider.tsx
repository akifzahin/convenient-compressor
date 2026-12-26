import { useState } from "react"

// Drag to wipe between the original and the smaller version, laid on top of each other.
export function CompareSlider({ before, after, w, h }: { before: string; after: string; w?: number; h?: number }) {
  const [pos, setPos] = useState(50)
  return (
    <div className="space-y-2">
      <div
        className="relative mx-auto w-full max-w-2xl overflow-hidden rounded-xl border bg-muted select-none"
        style={{ aspectRatio: `${w ?? 16} / ${h ?? 9}` }}
      >
        <img src={before} alt="Original" className="absolute inset-0 size-full object-contain" draggable={false} />
        <img
          src={after}
          alt="Smaller version"
          className="absolute inset-0 size-full object-contain"
          style={{ clipPath: `inset(0 0 0 ${pos}%)` }}
          draggable={false}
        />
        <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white shadow" style={{ left: `${pos}%` }} />
        <span className="absolute top-2 left-2 rounded bg-black/60 px-2 py-0.5 text-xs text-white">Original</span>
        <span className="absolute top-2 right-2 rounded bg-black/60 px-2 py-0.5 text-xs text-white">Smaller</span>
      </div>
      <input
        type="range"
        min={0}
        max={100}
        value={pos}
        onChange={(e) => setPos(Number(e.target.value))}
        aria-label="Drag to compare the original and the smaller version"
        className="mx-auto block w-full max-w-2xl accent-[var(--primary)]"
      />
    </div>
  )
}
