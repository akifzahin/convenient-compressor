import { cn } from "@/shared/lib/utils"

// frontend/public/android.svg used as a stencil, so the icon takes the colour of the text around it.
export function AndroidIcon({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn("inline-block shrink-0 bg-current [mask:url(/android.svg)_center/contain_no-repeat]", className)}
    />
  )
}
