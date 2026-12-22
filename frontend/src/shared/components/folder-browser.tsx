import { useCallback, useEffect, useState } from "react"
import { ChevronLeft, Folder, HardDrive, Loader2, X } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { api, type DirList } from "@/shared/lib/api"

// A folder picker that looks like the rest of the app. The Python side lists the folders.
export function FolderBrowser({
  title,
  start,
  onPick,
  onClose,
}: {
  title: string
  start?: string
  onPick: (path: string) => void
  onClose: () => void
}) {
  const [data, setData] = useState<DirList | null>(null)
  const [err, setErr] = useState("")
  const [loading, setLoading] = useState(true)

  const open = useCallback(async (p: string) => {
    setLoading(true)
    const r = await api<DirList>("/api/listdir", { path: p })
    setLoading(false)
    if (r.error) {
      setErr(r.error)
      return
    }
    setErr("")
    setData(r)
  }, [])

  useEffect(() => {
    void open(start ?? "")
  }, [open, start])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [onClose])

  const atRoots = data !== null && data.path === ""
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div className="flex max-h-[85vh] w-full max-w-xl flex-col rounded-2xl border bg-card shadow-2xl">
        <div className="flex items-center gap-2 border-b p-4">
          <Button
            variant="ghost"
            size="icon"
            aria-label="Up one level"
            disabled={!data || atRoots}
            onClick={() => void open(data?.parent ?? "")}
          >
            <ChevronLeft />
          </Button>
          <div className="min-w-0 flex-1">
            <div className="display font-bold">{title}</div>
            <div className="truncate text-sm text-muted-foreground" title={data?.path}>
              {atRoots ? "Pick a place to start" : (data?.path ?? "Loading...")}
            </div>
          </div>
          <Button variant="ghost" size="icon" aria-label="Close" onClick={onClose}>
            <X />
          </Button>
        </div>

        <div className="min-h-48 flex-1 overflow-y-auto p-2">
          {loading && !data && <Loader2 className="m-6 size-5 animate-spin text-muted-foreground" />}
          {err && <p className="p-3 text-sm text-destructive">{err}</p>}
          {data && data.dirs.length === 0 && !err && <p className="p-3 text-sm text-muted-foreground">No folders in here.</p>}
          {data?.dirs.map((d) => (
            <button
              key={d.path}
              type="button"
              onClick={() => void open(d.path)}
              className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            >
              {atRoots && d.name.startsWith("Drive") ? <HardDrive className="size-5 text-primary" /> : <Folder className="size-5 text-primary" />}
              <span className="truncate">{d.name}</span>
            </button>
          ))}
        </div>

        <div className="flex items-center justify-between gap-3 border-t p-4">
          <span className="text-sm text-muted-foreground">
            {data && !atRoots ? `${data.media} photo or video file${data.media === 1 ? "" : "s"} directly in here` : ""}
          </span>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button disabled={!data || atRoots} onClick={() => data && onPick(data.path)}>
              Choose this folder
            </Button>
          </div>
        </div>
      </div>
    </div>
  )
}
