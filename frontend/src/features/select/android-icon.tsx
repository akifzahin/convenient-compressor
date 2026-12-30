import { useState } from "react"
import { Smartphone } from "lucide-react"
import { cn } from "@/shared/lib/utils"

// Shows the official Android logo if it is saved as frontend/public/android.svg, otherwise a phone.
export function AndroidIcon({ className }: { className?: string }) {
  const [missing, setMissing] = useState(false)
  if (missing) return <Smartphone className={className} />
  return <img src="/android.svg" alt="" className={cn("object-contain", className)} onError={() => setMissing(true)} />
}
