import { fmt } from "@/shared/lib/format"
import { cn } from "@/shared/lib/utils"

// The signature element: the striped area is the space you get back, the solid bar is what remains.
export function SqueezeBar({
  before,
  after,
  className,
}: {
  before: number
  after: number | null
  className?: string
}) {
  const known = after !== null && before > 0
  const remaining = after ?? 0
  const keep = known ? Math.max(2, Math.min(100, (remaining / before) * 100)) : 100
  return (
    <div className={className}>
      <div className="relative h-12 overflow-hidden rounded-xl bg-[repeating-linear-gradient(135deg,var(--muted)_0_8px,transparent_8px_16px)] ring-1 ring-border">
        <div
          className={cn(
            "absolute inset-y-0 left-0 rounded-xl bg-primary transition-[width] duration-700 ease-out motion-reduce:transition-none",
            !known && "animate-pulse opacity-40",
          )}
          style={{ width: keep + "%" }}
        />
      </div>
      <div className="mt-2 flex justify-between text-sm">
        <span className="font-semibold text-primary">{known ? `${fmt(remaining)} after` : "Working it out..."}</span>
        <span className="text-muted-foreground">{fmt(before)} before</span>
      </div>
    </div>
  )
}
