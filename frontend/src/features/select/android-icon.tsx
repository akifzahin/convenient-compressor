import { cn } from "@/shared/lib/utils"

// android.svg used as a stencil, so the outline takes the colour of the text around it, like the other icons.
export function AndroidIcon({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn("inline-block shrink-0 bg-current [mask:url(/android.svg)_center/contain_no-repeat]", className)}
    />
  )
}
