import { Button } from "@/shared/ui/button"
import { Progress } from "@/shared/ui/progress"
import { api } from "@/shared/lib/api"
import { clock, fmt } from "@/shared/lib/format"
import { useApp } from "@/shared/lib/store"
import { cn } from "@/shared/lib/utils"

const shortPath = (p: string) => p.split(/[\\/]/).filter(Boolean).slice(-2).join(" / ")

export interface ScanNumbers {
  images: number
  videos: number
  bytes: number
  elapsed: number
  folder: string
  status?: string
}

// Live numbers while folders are being read, on this PC or on a phone.
export function ScanStats({ scan, onCancel, className }: { scan: ScanNumbers; onCancel: () => void; className?: string }) {
  const total = scan.images + scan.videos
  return (
    <div className={cn("rounded-2xl border bg-card p-6", className)}>
      <div className="display text-4xl font-extrabold tabular-nums">{total.toLocaleString()}</div>
      <div className="text-muted-foreground">files found so far</div>
      <Progress value={null} className="mt-4 h-2" />
      <div className="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        <span>{scan.images.toLocaleString()} photos</span>
        <span>{scan.videos.toLocaleString()} videos</span>
        <span>{fmt(scan.bytes)}</span>
        <span className="text-muted-foreground">{clock(scan.elapsed)}</span>
      </div>
      {(scan.status || scan.folder) && (
        <p className="mt-1 truncate text-sm text-muted-foreground" title={scan.status || scan.folder} aria-live="polite">
          {scan.status || "Reading " + shortPath(scan.folder)}
        </p>
      )}
      <Button size="sm" className="mt-4 bg-destructive text-white hover:bg-destructive/90" onClick={onCancel}>
        Cancel
      </Button>
    </div>
  )
}

// The PC scan's numbers. Shows nothing when no scan is running.
export function ScanPanel() {
  const scan = useApp((s) => s.scan)
  if (!scan) return null
  return <ScanStats scan={scan} className="mt-6" onCancel={() => void api("/api/scancancel")} />
}
