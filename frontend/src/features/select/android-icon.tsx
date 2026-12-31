import { cn } from "@/shared/lib/utils"

// The official Android head, kept in its own colours.
export function AndroidIcon({ className }: { className?: string }) {
  return <img src="/android.svg" alt="" className={cn("shrink-0 object-contain", className)} />
}
