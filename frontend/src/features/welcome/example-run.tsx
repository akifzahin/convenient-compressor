import { useEffect, useState } from "react"
import { cn } from "@/shared/lib/utils"

const TOTAL = 70 // squares in the grid, one square = 1 GB
const KEPT = 25
const FREED = TOTAL - KEPT

const ease = (x: number) => x * x * (3 - 2 * x)

// One cycle (6.2 s): full grid, squeeze, hold the result, quickly refill. Returns how many squares are freed right now.
function useSqueezeLoop(): number {
  const [freed, setFreed] = useState(0)
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setFreed(FREED) // no motion for people who asked for less: show the finished picture
      return
    }
    let raf = 0
    let start: number | null = null
    const tick = (t: number) => {
      if (start === null) start = t
      const T = (t - start) % 6200
      let f: number
      if (T < 1200) f = 0
      else if (T < 3400) f = Math.round(FREED * ease((T - 1200) / 2200))
      else if (T < 5600) f = FREED
      else f = Math.round(FREED * (1 - ease((T - 5600) / 600)))
      setFreed(f) // React skips the re-render when the number did not change
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [])
  return freed
}

export function ExampleRun() {
  const freed = useSqueezeLoop()
  return (
    <div className="rounded-2xl border bg-card p-5">
      <div className="flex items-baseline justify-between">
        <span className="text-sm text-muted-foreground">An example run</span>
        <span className="rounded-full bg-primary/10 px-2.5 py-0.5 text-sm font-medium text-primary">
          {freed ? `saves ${Math.round((freed / TOTAL) * 100)}%` : `${TOTAL} GB`}
        </span>
      </div>
      <div className="my-4 grid grid-cols-10 gap-1" role="img" aria-label={`Example: ${TOTAL} GB of files shrinks to ${KEPT} GB`}>
        {Array.from({ length: TOTAL }, (_, i) => (
          <div
            key={i}
            className={cn(
              "aspect-square rounded-[3px] border transition-all duration-300",
              i >= TOTAL - freed ? "scale-75 border-dashed border-border bg-transparent" : "border-transparent bg-primary",
            )}
          />
        ))}
      </div>
      <div className="flex items-baseline justify-between">
        <span className="display text-3xl font-bold tracking-tight">{TOTAL - freed} GB</span>
        <span className="text-sm text-muted-foreground">was {TOTAL} GB, each square is 1 GB</span>
      </div>
    </div>
  )
}