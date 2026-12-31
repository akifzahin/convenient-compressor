import { api, sleep, type FFInfo, type Item } from "@/shared/lib/api"
import { useApp } from "@/shared/lib/store"

interface ScanStatus {
  state: "idle" | "scanning" | "done" | "cancelled" | "error"
  images: number
  videos: number
  bytes: number
  folder: string
  status: string
  note: string
  elapsed: number
  error: string
  items?: Item[]
}

const STALE = "The Python server is older than this page. Close the dev.bat window, start it again, then retry."

// Asks the engine how the scan is going until it stops, showing the numbers on screen meanwhile.
async function pollScan(): Promise<ScanStatus> {
  const { patch } = useApp.getState()
  try {
    for (;;) {
      await sleep(300)
      const st = await api<ScanStatus>("/api/scanstatus")
      if (st.state !== "scanning") {
        const seen = useApp.getState().scan
        if (st.state === "done" && seen) patch({ scan: { ...seen, status: "Preparing your report..." } })
        return st
      }
      patch({ scan: { images: st.images, videos: st.videos, bytes: st.bytes, folder: st.folder, status: st.status ?? "", elapsed: st.elapsed } })
    }
  } catch (e) {
    patch({ scan: null })
    throw e
  }
}

// The graphics card check runs a tiny test video, which takes a few seconds. Nothing waits for it.
async function checkGraphicsCard() {
  const ff = await api<FFInfo>("/api/ffinfo", { gpu: true })
  const { vspeed, patch } = useApp.getState()
  patch({ ff, vspeed: ff.gpu ? "gpu" : vspeed === "gpu" ? "cpu" : vspeed })
}

// Finds the photos and videos in the chosen folders and files, then moves on:
// to Setup when there are videos but no FFmpeg yet, otherwise straight to the Report.
// Returns an error message, or "" when it worked.
// With stay, it does not move on to the report: the caller starts compressing itself.
export async function scanAndRoute(stay = false): Promise<string> {
  try {
    return await run(stay)
  } finally {
    useApp.getState().patch({ scan: null })
  }
}

async function run(stay: boolean): Promise<string> {
  const { folders, files, recursive, patch } = useApp.getState()
  const start = await api<{ ok?: boolean; error?: string }>("/api/scanstart", { kind: "both", folders, files, recursive, turbo: true })
  if (start.error === "unknown endpoint") return STALE
  if (start.error) return start.error
  patch({ scanNote: "", scan: { images: 0, videos: 0, bytes: 0, folder: "", status: "", elapsed: 0 } })

  const res = await pollScan()
  if (res.state === "cancelled") return "Scan cancelled."
  if (res.state === "error") return res.error || "The scan failed."

  const items: Record<number, Item> = {}
  for (const it of res.items ?? []) items[it.id] = it
  const list = Object.values(items)
  if (list.length === 0) return "No photos or videos found there."
  patch({ items, allItems: items, scope: "", scanNote: res.note ?? "" })

  let ff = useApp.getState().ff
  if (!ff) {
    ff = await api<FFInfo>("/api/ffinfo", {})
    patch({ ff })
    void checkGraphicsCard()
  }
  const hasVideo = list.some((i) => i.kind === "video")
  if (hasVideo && !ff.path) patch({ step: "setup", afterSetup: "report" })
  else if (!stay) patch({ step: "report" })
  return ""
}
