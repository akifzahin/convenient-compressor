import { useState, type DragEvent } from "react"
import { FileVideo, Folder, Image as ImageIcon, Upload, X, type LucideIcon } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Checkbox } from "@/shared/ui/checkbox"
import { Input } from "@/shared/ui/input"
import { FolderBrowser } from "@/shared/components/folder-browser"
import { baseName, dirName } from "@/shared/lib/format"
import { scanAndRoute } from "@/features/select/scan"
import { useApp } from "@/shared/lib/store"
import { cn } from "@/shared/lib/utils"

const VIDEO_FILE = /\.(mp4|mov|mkv|avi|wmv|m4v|webm|ts|mts|m2ts|flv)$/i

// A browser hides where a dropped file lives. Inside the app window (pywebview) the path is available.
function droppedPath(f: File): string {
  const x = f as File & { path?: string; pywebviewFullPath?: string }
  return x.pywebviewFullPath || x.path || ""
}

function Row({ icon: Icon, name, meta, onRemove }: { icon: LucideIcon; name: string; meta: string; onRemove: () => void }) {
  return (
    <li className="flex items-center gap-3 rounded-xl border bg-card px-4 py-3">
      <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
        <Icon className="size-5" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="truncate font-medium">{name}</div>
        <div className="truncate text-sm text-muted-foreground" title={meta}>
          {meta}
        </div>
      </div>
      <Button variant="ghost" size="icon" aria-label={"Remove " + name} onClick={onRemove}>
        <X />
      </Button>
    </li>
  )
}

export function Select() {
  const { folders, files, recursive, patch } = useApp()
  const [paste, setPaste] = useState("")
  const [showPaste, setShowPaste] = useState(false)
  const [msg, setMsg] = useState("")
  const [busy, setBusy] = useState(false)
  const [browse, setBrowse] = useState(false)
  const [over, setOver] = useState(false)
  const count = folders.length + files.length

  const addFolders = (ps: string[]) => patch({ folders: [...new Set([...folders, ...ps])] })
  const addFiles = (ps: string[]) => patch({ files: [...new Set([...files, ...ps])] })

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setOver(false)
    const items = Array.from(e.dataTransfer.items as DataTransferItemList)
    const dirs: string[] = []
    const fls: string[] = []
    Array.from(e.dataTransfer.files as FileList).forEach((f, i) => {
      const path = droppedPath(f)
      if (!path) return
      if (items[i]?.webkitGetAsEntry?.()?.isDirectory) dirs.push(path)
      else fls.push(path)
    })
    if (dirs.length + fls.length === 0) {
      setMsg("Dropping only works in the app window. In the browser, use Browse your computer.")
      return
    }
    setMsg("")
    patch({ folders: [...new Set([...folders, ...dirs])], files: [...new Set([...files, ...fls])] })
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
      <h1 className="display text-4xl font-extrabold tracking-tight sm:text-5xl">Add your photos and videos</h1>
      <p className="mt-3 mb-6 max-w-xl text-muted-foreground">Pick folders or single files. Nothing is changed yet.</p>

      <div
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(false)
        }}
        onDrop={onDrop}
        onClick={(e) => {
          if (!(e.target as HTMLElement).closest("button,input,a")) setBrowse(true)
        }}
        className={cn(
          "cursor-pointer rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors",
          over ? "border-primary bg-primary/10" : "border-border bg-card",
        )}
      >
        <Upload className="mx-auto size-10 text-primary" />
        <h2 className="display mt-3 text-2xl font-bold">Drop photos, videos or folders here</h2>
        <p className="mt-1 text-muted-foreground">or</p>
        <Button size="lg" className="mt-4 h-12 rounded-xl px-8 text-base" onClick={() => setBrowse(true)}>
          Browse your computer
        </Button>
        <div className="mt-4">
          {showPaste ? (
            <Input
              autoFocus
              value={paste}
              onChange={(e) => setPaste(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  const v = paste.trim().replace(/^"|"$/g, "")
                  if (v) addFolders([v])
                  setPaste("")
                }
              }}
              placeholder="Paste a folder path and press Enter"
              className="mx-auto max-w-md"
            />
          ) : (
            <button type="button" className="text-sm text-muted-foreground underline hover:text-foreground" onClick={() => setShowPaste(true)}>
              Paste a folder path instead
            </button>
          )}
        </div>
      </div>

      {count > 0 && (
        <ul className="mt-6 space-y-2">
          {folders.map((p) => (
            <Row key={"d" + p} icon={Folder} name={baseName(p)} meta={p} onRemove={() => patch({ folders: folders.filter((x) => x !== p) })} />
          ))}
          {files.map((p) => (
            <Row
              key={"f" + p}
              icon={VIDEO_FILE.test(p) ? FileVideo : ImageIcon}
              name={baseName(p)}
              meta={dirName(p)}
              onRemove={() => patch({ files: files.filter((x) => x !== p) })}
            />
          ))}
        </ul>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        {folders.length > 0 ? (
          <label className="flex items-center gap-2 text-sm">
            <Checkbox checked={recursive} onCheckedChange={(v) => patch({ recursive: v === true })} />
            Include folders inside folders
          </label>
        ) : (
          <span className="text-sm text-muted-foreground">{count ? "" : "Add something to continue."}</span>
        )}
        <Button size="lg" disabled={count === 0 || busy} onClick={next}>
          Continue
        </Button>
      </div>
      {msg && <p className="mt-3 text-sm text-muted-foreground">{msg}</p>}

      {browse && (
        <FolderBrowser
          title="Add photos, videos or folders"
          onClose={() => setBrowse(false)}
          onPick={(p) => {
            addFolders([p])
            setBrowse(false)
          }}
          onPickFiles={(ps) => {
            addFiles(ps)
            setBrowse(false)
          }}
        />
      )}
    </div>
  )
}
