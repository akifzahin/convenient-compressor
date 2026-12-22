import { api, type FFInfo, type Item } from "@/shared/lib/api"
import { useApp } from "@/shared/lib/store"

// Finds the photos and videos in the chosen folders and files, then moves on:
// to Setup when there are videos but no FFmpeg yet, otherwise straight to the Report.
// Returns an error message, or "" when it worked.
export async function scanAndRoute(): Promise<string> {
  const { folders, files, recursive, patch } = useApp.getState()
  const items: Record<number, Item> = {}
  for (const kind of ["image", "video"] as const) {
    const r = await api<{ items?: Item[]; error?: string }>("/api/scan", { kind, folders, files, recursive })
    if (r.error) return r.error
    for (const it of r.items ?? []) items[it.id] = it
  }
  const list = Object.values(items)
  if (list.length === 0) return "No photos or videos found there."
  patch({ items, allItems: items, scope: "" })

  let ff = useApp.getState().ff
  if (!ff) {
    ff = await api<FFInfo>("/api/ffinfo", { gpu: true })
    const was = useApp.getState().vspeed
    patch({ ff, vspeed: ff.gpu ? "gpu" : was === "gpu" ? "cpu" : was })
  }
  const hasVideo = list.some((i) => i.kind === "video")
  if (hasVideo && !ff.path) patch({ step: "setup", afterSetup: "report" })
  else patch({ step: "report" })
  return ""
}
