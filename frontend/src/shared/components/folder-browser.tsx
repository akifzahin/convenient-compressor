import { useCallback, useEffect, useState } from "react"
import { ChevronLeft, FileVideo, Folder, FolderPlus, HardDrive, Image as ImageIcon, Loader2, X } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { api, type DirList } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"
import { cn } from "@/shared/lib/utils"

type Filter = "all" | "image" | "video"
const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "image", label: "Photos" },
  { id: "video", label: "Videos" },
]

// A picker that looks like the rest of the app. The Python side lists the folders and files.
// Without onPickFiles it only picks a folder. With onPickFiles it also lists files that can be ticked.
export function FolderBrowser({
  title,
  start,
  onPick,
  onPickFiles,
  onClose,
}: {
  title: string
  start?: string
  onPick: (path: string) => void
  onPickFiles?: (paths: string[]) => void
  onClose: () => void
}) {
  const [data, setData] = useState<DirList | null>(null)
  const [err, setErr] = useState("")
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState<Filter>("all")
  const [picked, setPicked] = useState<string[]>([])
  const [naming, setNaming] = useState<string | null>(null) // the new folder's name while it is being typed

  const open = useCallback(async (p: string) => {
    setLoading(true)
    const r = await api<DirList>("/api/listdir", { path: p })
    setLoading(false)
    if (r.error) {
      setErr(r.error)
      return
    }
    setErr("")
    setNaming(null)
    setPicked([])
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

  const create = async () => {
    const r = await api<{ path?: string; error?: string }>("/api/mkdir", { path: data?.path, name: naming })
    if (r.path) await open(r.path)
    else setErr(r.error ?? "Couldn't make that folder.")
  }

  const atRoots = data !== null && data.path === ""
  const fileMode = onPickFiles !== undefined
  const files = fileMode ? (data?.files ?? []).filter((f) => filter === "all" || f.kind === filter) : []
  const nothing = data !== null && data.dirs.length === 0 && files.length === 0 && !err
  const toggle = (path: string) => setPicked((cur) => (cur.includes(path) ? cur.filter((x) => x !== path) : [...cur, path]))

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

        {fileMode && !atRoots && (
          <div className="flex gap-1 border-b px-4 py-2">
            {FILTERS.map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => setFilter(f.id)}
                className={cn(
                  "rounded-full px-3 py-1 text-sm",
                  filter === f.id ? "bg-primary/10 font-medium text-primary" : "text-muted-foreground hover:text-foreground",
                )}
              >
                {f.label}
              </button>
            ))}
          </div>
        )}

        <div className="min-h-48 flex-1 overflow-y-auto p-2">
          {loading && !data && <Loader2 className="m-6 size-5 animate-spin text-muted-foreground" />}
          {err && <p className="p-3 text-sm text-destructive">{err}</p>}
          {nothing && <p className="p-3 text-sm text-muted-foreground">{fileMode ? "No folders or matching files in here." : "No folders in here."}</p>}
          {data?.dirs.map((d) => (
            <button
              key={d.path}
              type="button"
              onClick={() => void open(d.path)}
              className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            >
              {atRoots && d.name.startsWith("Drive") ? <HardDrive className="size-5 text-data" /> : <Folder className="size-5 text-data" />}
              <span className="truncate">{d.name}</span>
            </button>
          ))}
          {files.map((f) => (
            <label key={f.path} className="flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 hover:bg-accent">
              <input type="checkbox" className="size-4 accent-primary" checked={picked.includes(f.path)} onChange={() => toggle(f.path)} />
              {f.kind === "video" ? <FileVideo className="size-5 text-data" /> : <ImageIcon className="size-5 text-data" />}
              <span className="min-w-0 flex-1 truncate">{f.name}</span>
              <span className="text-sm text-muted-foreground tabular-nums">{fmt(f.size)}</span>
            </label>
          ))}
          {fileMode && (data?.more ?? 0) > 0 && (
            <p className="p-3 text-sm text-muted-foreground">
              {data?.more} more files are not listed here. Add the whole folder to include them.
            </p>
          )}
        </div>

        {!atRoots && data && (
          <div className="flex gap-2 border-t px-4 py-2">
            {naming === null ? (
              <Button variant="ghost" size="sm" onClick={() => setNaming("")}>
                <FolderPlus /> New folder
              </Button>
            ) : (
              <form
                className="flex flex-1 gap-2"
                onSubmit={(e) => {
                  e.preventDefault()
                  void create()
                }}
              >
                <input
                  autoFocus
                  value={naming}
                  onChange={(e) => setNaming(e.target.value)}
                  placeholder="Name of the new folder"
                  aria-label="Name of the new folder"
                  className="min-w-0 flex-1 rounded-md border bg-background px-3 py-1.5 text-sm"
                />
                <Button type="submit" size="sm" disabled={!naming.trim()}>
                  Create
                </Button>
                <Button type="button" variant="ghost" size="sm" onClick={() => setNaming(null)}>
                  Cancel
                </Button>
              </form>
            )}
          </div>
        )}

        <div className="flex items-center justify-between gap-3 border-t p-4">
          <span className="text-sm text-muted-foreground">
            {data && !atRoots ? `${data.media} photo or video file${data.media === 1 ? "" : "s"} directly in here` : ""}
          </span>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button variant={picked.length > 0 ? "outline" : "default"} disabled={!data || atRoots} onClick={() => data && onPick(data.path)}>
              {fileMode ? "Add this folder" : "Choose this folder"}
            </Button>
            {onPickFiles && picked.length > 0 && (
              <Button onClick={() => onPickFiles(picked)}>
                Add {picked.length} file{picked.length === 1 ? "" : "s"}
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
