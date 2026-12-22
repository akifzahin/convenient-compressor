import { useState, type DragEvent } from "react"
import { FileVideo, FolderPlus, Image as ImageIcon, X } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Card, CardContent } from "@/shared/ui/card"
import { Checkbox } from "@/shared/ui/checkbox"
import { Input } from "@/shared/ui/input"
import { FolderBrowser } from "@/shared/components/folder-browser"
import { api, type Kind } from "@/shared/lib/api"
import { baseName } from "@/shared/lib/format"
import { scanAndRoute } from "@/features/select/scan"
import { useApp } from "@/shared/lib/store"
import { cn } from "@/shared/lib/utils"

function Chip({ label, title, onRemove }: { label: string; title: string; onRemove: () => void }) {
  return (
    <span title={title} className="inline-flex max-w-full items-center gap-1 rounded-md bg-secondary py-1 pr-1 pl-3 text-sm">
      <span className="max-w-[26rem] truncate">{label}</span>
      <button
        type="button"
        onClick={onRemove}
        aria-label={"Remove " + label}
        className="rounded p-1 text-muted-foreground hover:text-foreground"
      >
        <X className="size-3.5" />
      </button>
    </span>
  )
}

// A browser hides where a dropped file lives. Inside the app window (pywebview) the path is available.
function droppedPath(f: File): string {
  const x = f as File & { path?: string; pywebviewFullPath?: string }
  return x.pywebviewFullPath || x.path || ""
}

export function Select() {
  const { folders, files, recursive, patch } = useApp()
  const [paste, setPaste] = useState("")
  const [msg, setMsg] = useState("")
  const [busy, setBusy] = useState(false)
  const [browse, setBrowse] = useState(false)
  const [over, setOver] = useState(false)
  const count = folders.length + files.length

  const addFolder = (p: string) => {
    const v = p.trim().replace(/^"|"$/g, "")
    if (v && !folders.includes(v)) patch({ folders: [...folders, v] })
  }

  const pickFiles = async (kind: Kind) => {
    const r = await api<{ paths?: string[]; error?: string }>("/api/pickfiles", { kind })
    if (r.error) setMsg(r.error)
    else if (r.paths) patch({ files: [...new Set([...files, ...r.paths])] })
  }

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setOver(false)
    const paths = Array.from(e.dataTransfer.files as FileList).map(droppedPath).filter(Boolean)
    if (paths.length === 0) {
      setMsg("A web page can't see where dropped files are stored. Use Add a folder instead (the app window version supports dropping).")
      return
    }
    setMsg("")
    patch({ files: [...new Set([...files, ...paths])] })
  }

  const next = async () => {
    setBusy(true)
    setMsg("Looking...")
    const err = await scanAndRoute()
    setBusy(false)
    setMsg(err)
  }

  return (
    <div className="max-w-3xl">
      <h1 className="display text-4xl font-extrabold tracking-tight sm:text-5xl">What should we shrink?</h1>
      <p className="mt-3 mb-6 max-w-xl text-muted-foreground">
        Add folders or files. Nothing is changed or deleted at this point.
      </p>

      <Card>
        <CardContent className="space-y-5">
          <div
            onDragOver={(e) => {
              e.preventDefault()
              setOver(true)
            }}
            onDragLeave={() => setOver(false)}
            onDrop={onDrop}
            className={cn(
              "space-y-3 rounded-lg border-2 border-dashed p-5 transition-colors",
              over ? "border-primary bg-primary/10" : "border-border",
            )}
          >
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => setBrowse(true)}>
                <FolderPlus /> Add a folder
              </Button>
              <Button variant="secondary" onClick={() => void pickFiles("image")}>
                <ImageIcon /> Add photos
              </Button>
              <Button variant="secondary" onClick={() => void pickFiles("video")}>
                <FileVideo /> Add videos
              </Button>
            </div>
            <p className="text-sm text-muted-foreground">You can also drop files here.</p>
            <Input
              value={paste}
              onChange={(e) => setPaste(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  addFolder(paste)
                  setPaste("")
                }
              }}
              placeholder="Or paste a folder path and press Enter"
              className="max-w-lg"
            />
          </div>

          {count > 0 && (
            <div className="flex flex-wrap gap-2">
              {folders.map((p) => (
                <Chip
                  key={"d" + p}
                  label={"📁 " + baseName(p)}
                  title={p}
                  onRemove={() => patch({ folders: folders.filter((x) => x !== p) })}
                />
              ))}
              {files.map((p) => (
                <Chip key={"f" + p} label={baseName(p)} title={p} onRemove={() => patch({ files: files.filter((x) => x !== p) })} />
              ))}
            </div>
          )}

          <label className="flex items-center gap-2 text-sm">
            <Checkbox checked={recursive} onCheckedChange={(v) => patch({ recursive: v === true })} />
            Include folders inside folders
          </label>

          <div className="flex items-center justify-between gap-3">
            <span className="text-sm text-muted-foreground">{msg || (count ? "" : "Add something to continue.")}</span>
            <Button size="lg" disabled={count === 0 || busy} onClick={next}>
              Continue
            </Button>
          </div>
        </CardContent>
      </Card>

      {browse && (
        <FolderBrowser
          title="Add a folder"
          onClose={() => setBrowse(false)}
          onPick={(p) => {
            addFolder(p)
            setBrowse(false)
          }}
        />
      )}
    </div>
  )
}
