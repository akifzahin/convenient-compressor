import { Check } from "lucide-react"
import { cn } from "@/shared/lib/utils"
import type { Step } from "@/shared/lib/store"

// The progress bar at the top: numbered circles that turn into ticks, joined by lines that fill in as you move on.
// Finished steps are buttons when `onGo` is given, so you can jump back to them.
export function Stepper({
  steps,
  current,
  onGo,
}: {
  steps: { id: Step; label: string }[]
  current: number
  onGo?: (id: Step) => void
}) {
  return (
    <ol className="mb-10 flex items-center" aria-label="Progress">
      {steps.map((s, i) => {
        const done = i < current
        const active = i === current
        const last = i === steps.length - 1
        const clickable = done && !!onGo
        const inner = (
          <>
            <span
              className={cn(
                "grid size-9 shrink-0 place-items-center rounded-full border-2 text-sm font-bold transition-all duration-500",
                done && "border-primary bg-primary text-primary-foreground",
                active && "step-pulse scale-110 border-primary bg-card text-primary",
                !done && !active && "border-border bg-card text-muted-foreground",
                clickable && "group-hover:scale-110 group-hover:shadow-md group-hover:shadow-primary/40",
              )}
            >
              {done ? <Check className="pop-in size-4" strokeWidth={3} /> : i + 1}
            </span>
            <span
              className={cn(
                "text-sm transition-colors duration-300",
                active ? "inline font-bold text-foreground" : "hidden font-medium sm:inline",
                done && "text-foreground",
                !done && !active && "text-muted-foreground",
                clickable && "group-hover:text-primary",
              )}
            >
              {s.label}
            </span>
          </>
        )
        return (
          <li key={s.id} className={cn("flex items-center", !last && "flex-1")} aria-current={active ? "step" : undefined}>
            {clickable ? (
              <button
                type="button"
                title={`Back to ${s.label}`}
                onClick={() => onGo(s.id)}
                className="group flex items-center gap-2.5 rounded-full focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              >
                {inner}
              </button>
            ) : (
              <div className="flex items-center gap-2.5">{inner}</div>
            )}
            {!last && (
              <span className="mx-3 h-0.5 flex-1 overflow-hidden rounded-full bg-border" aria-hidden="true">
                <span
                  className={cn(
                    "block h-full origin-left rounded-full bg-primary transition-transform duration-700 ease-out",
                    done ? "scale-x-100" : "scale-x-0",
                  )}
                />
              </span>
            )}
          </li>
        )
      })}
    </ol>
  )
}
