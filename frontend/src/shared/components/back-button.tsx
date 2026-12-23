import { ArrowLeft } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { cn } from "@/shared/lib/utils"

// The Back button used on every screen. Same size as the Continue button next to it, and the arrow moves left on hover.
export function BackButton({ onClick, className }: { onClick: () => void; className?: string }) {
  return (
    <Button variant="outline" size="lg" className={cn("group gap-2 px-6", className)} onClick={onClick}>
      <ArrowLeft className="size-4 transition-transform group-hover:-translate-x-1" />
      Back
    </Button>
  )
}
