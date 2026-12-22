import { useCountUp } from "@/shared/hooks/use-count-up"
import { fmt } from "@/shared/lib/format"
import { cn } from "@/shared/lib/utils"

// The big number that every screen leads with. Give `bytes` to count up and format as a size,
// or give `value` (and optionally `unit`) to show text as it is.
export function Hero({
  value,
  bytes,
  unit,
  label,
  className,
}: {
  value?: string
  bytes?: number
  unit?: string
  label?: string
  className?: string
}) {
  const animated = useCountUp(bytes ?? 0)
  let big = value ?? ""
  let small = unit
  if (bytes !== undefined) {
    const [n, u] = fmt(animated).split(" ")
    big = n
    small = u
  }
  return (
    <div>
      <div
        className={cn(
          "display text-[clamp(64px,14vw,120px)] leading-[0.95] font-extrabold tracking-[-0.04em] text-primary tabular-nums",
          className,
        )}
      >
        {big}
        {small && <span className="ml-2 text-[0.32em] font-bold tracking-tight">{small}</span>}
      </div>
      {label && <p className="mt-1 text-lg text-muted-foreground">{label}</p>}
    </div>
  )
}
