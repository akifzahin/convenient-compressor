import { useEffect, useState } from "react"
import { api } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"

// A running total across every run, kept on this computer.
export function Tally() {
  const [t, setT] = useState<{ files: number; saved: number } | null>(null)
  useEffect(() => void api<{ files: number; saved: number }>("/api/tally").then(setT), [])
  if (!t?.files) return null
  return (
    <p className="text-sm text-muted-foreground">
      All time: your smaller copies take <span className="font-semibold text-foreground">{fmt(t.saved)}</span> less than their originals, across{" "}
      {t.files.toLocaleString()} file{t.files === 1 ? "" : "s"}.
    </p>
  )
}
