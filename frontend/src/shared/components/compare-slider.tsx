import { useState } from "react"
import { ChevronsLeftRight } from "lucide-react"

const clamp = (n: number) => Math.max(0, Math.min(100, n))

// The original on the left of the white line, the compressed copy on the right. Drag the line.
export function CompareSlider({ before, after, w, h }: { before: string; after: string; w?: number; h?: number }) {
  const [pos, setPos] = useState(50)
  const move = (e: React.PointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    setPos(clamp(((e.clientX - box.left) / box.width) * 100))
  }
  return (
    <div
      className="relative mx-auto w-full max-w-2xl cursor-ew-resize touch-none overflow-hidden rounded-xl border bg-muted select-none"
      style={{ aspectRatio: `${w ?? 16} / ${h ?? 9}` }}
      onPointerDown={(e) => {
        e.currentTarget.setPointerCapture(e.pointerId)
        move(e)
      }}
      onPointerMove={(e) => {
        if (e.currentTarget.hasPointerCapture(e.pointerId)) move(e)
      }}
    >
      <img src={before} alt="Original" className="absolute inset-0 size-full object-contain" draggable={false} />
      <img
        src={after}
        alt="Compressed version"
        className="absolute inset-0 size-full object-contain"
        style={{ clipPath: `inset(0 0 0 ${pos}%)` }}
        draggable={false}
      />
      <div
        role="slider"
        tabIndex={0}
        aria-label="Drag to compare the original and the compressed version"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pos)}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft") setPos((p) => clamp(p - 5))
          if (e.key === "ArrowRight") setPos((p) => clamp(p + 5))
        }}
        className="absolute inset-y-0 w-1 -translate-x-1/2 bg-white shadow outline-none focus-visible:bg-primary"
        style={{ left: `${pos}%` }}
      >
        <ChevronsLeftRight className="absolute top-1/2 left-1/2 size-8 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white p-1.5 text-black shadow" />
      </div>
      {pos > 15 && <span className="pointer-events-none absolute top-2 left-2 rounded bg-black/60 px-2 py-0.5 text-xs text-white">Original</span>}
      {pos < 82 && <span className="pointer-events-none absolute top-2 right-2 rounded bg-black/60 px-2 py-0.5 text-xs text-white">Compressed</span>}
    </div>
  )
}
