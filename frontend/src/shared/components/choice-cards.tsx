import { cn } from "@/shared/lib/utils"

export interface Opt<T extends string> {
  value: T
  title: string
  hint: string
  disabled?: boolean
}

export function ChoiceCards<T extends string>({
  options,
  value,
  onChange,
}: {
  options: Opt<T>[]
  value: T
  onChange: (v: T) => void
}) {
  return (
    <div role="radiogroup" className="grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-2.5">
      {options.map((o) => {
        const on = o.value === value
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={on}
            disabled={o.disabled}
            onClick={() => onChange(o.value)}
            className={cn(
              "relative rounded-lg border px-3.5 py-3 text-left transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-45",
              on
                ? "border-primary bg-primary/10 shadow-[inset_4px_0_0_var(--primary)]"
                : "border-border bg-card hover:border-primary/60",
            )}
          >
            <span className="block font-semibold">{o.title}</span>
            <span className="block text-sm text-muted-foreground">{o.hint}</span>
            {on && <span className="absolute top-2.5 right-3 font-bold text-primary">✓</span>}
          </button>
        )
      })}
    </div>
  )
}
