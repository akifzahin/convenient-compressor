import { useEffect, useState } from "react"
import { TriangleAlert } from "lucide-react"
import { Progress } from "@/shared/ui/progress"
import { api, sleep, type Item } from "@/shared/lib/api"
import { useApp } from "@/shared/lib/store"

interface Special {
  running: boolean
  done: number
  total: number
  ultra: number
  motion: number
  hdr: number
}

const count = (n: number, one: string, many: string) => `${n.toLocaleString()} ${n === 1 ? one : many}`

// Warns about files that compression would damage. The check runs in the background.
export function SpecialNote({ items }: { items: Item[] }) {
  const protect = useApp((s) => s.protect)
  const [found, setFound] = useState<Special | null>(null)

  useEffect(() => {
    let alive = true
    useApp.setState({ hdrFound: -1 })
    void (async () => {
      const ids = items.map((i) => i.id)
      while (alive) {
        const s = await api<Special>("/api/special", { ids })
        if (!alive) return
        setFound(s)
        if (!s.running) useApp.setState({ hdrFound: s.hdr })
        if (!s.running) return
        await sleep(1000)
      }
    })()
    return () => {
      alive = false
    }
  }, [items])

  if (!found) return null
  if (found.running) {
    return (
      <div className="mt-4 space-y-2">
        <p className="text-sm text-muted-foreground">
          Checking for special phone photos and HDR videos: {found.done.toLocaleString()} of {found.total.toLocaleString()}
        </p>
        <Progress value={found.total ? (found.done / found.total) * 100 : null} className="h-2" />
      </div>
    )
  }
  const parts = [
    found.ultra ? count(found.ultra, "Ultra HDR photo", "Ultra HDR photos") : "",
    found.motion ? count(found.motion, "Motion Photo", "Motion Photos") : "",
    found.hdr ? count(found.hdr, "HDR video", "HDR videos") : "",
  ].filter(Boolean)
  if (!parts.length) return null
  return (
    <div className="mt-4 flex gap-3 rounded-lg bg-[var(--warning-bg)] p-4 text-sm">
      <TriangleAlert className="size-5 shrink-0" />
      <p>
        <span className="font-semibold">
          {parts.join(", ")} found.
        </span>{" "}
        {protect
          ? "These will be skipped so their glow, motion or colours are not lost. You can change this on the next screen."
          : "You chose to compress these too, so their glow, motion or colours will be lost."}
      </p>
    </div>
  )
}
