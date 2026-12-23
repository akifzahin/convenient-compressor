import type { ReactNode } from "react"
import { ArrowRight } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { cn } from "@/shared/lib/utils"

// The main "go forward" button. Same size as the Back button, filled, and the arrow moves right on hover.
export function ContinueButton({
  onClick,
  disabled,
  className,
  children = "Continue",
}: {
  onClick: () => void
  disabled?: boolean
  className?: string
  children?: ReactNode
}) {
  return (
    <Button
      size="lg"
      disabled={disabled}
      className={cn("group gap-2 px-8 font-semibold shadow-lg shadow-primary/30", className)}
      onClick={onClick}
    >
      {children}
      <ArrowRight className="size-4 transition-transform group-hover:translate-x-1" />
    </Button>
  )
}
