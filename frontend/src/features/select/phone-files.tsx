import { useEffect, useRef, useState } from "react"
import { Check, FileVideo, Folder, FolderOpen, Image as ImageIcon, Play, Trash2, TriangleAlert } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Checkbox } from "@/shared/ui/checkbox"
import { Progress } from "@/shared/ui/progress"
import { ScanStats, type ScanNumbers } from "@/shared/components/scan-panel"
import { api, sleep } from "@/shared/lib/api"
import { fmt, fmtDur } from "@/shared/lib/format"
import { RunLog } from "@/shared/components/run-log"
import { view } from "@/shared/lib/store"
import { cn } from "@/shared/lib/utils"

interface PhoneFolder {
  path: string
  name: string
  files: number
  bytes: number
  videos: number
}

export interface Move {
  state: "idle" | "copying" | "checking" | "done" | "deleting" | "deleted"
  dest: string
  files_done: number
  files_total: number
  bytes_done: number
  bytes_total: number
  checked_bytes: number
  check_total: number
  verified: number
  verified_bytes: number
  failed: { name: string; why: string }[]
  failed_count: number
  error: string
  cancelled: boolean
  interrupted?: boolean
  unfinished?: number
  deletable?: number
  deletable_bytes?: number
  adopting?: boolean
  delete_total?: number
  delete_done?: number
  rate?: number
  speed?: number
  name?: string
  log?: { level: string; text: string }[]
  deleted: number
  deleted_bytes: number
  kept: number
}

const count = (n: number) => `${n} file${n === 1 ? "" : "s"}`

const SHADES = ["bg-data", "bg-data/70", "bg-data/85", "bg-data/55"]

// Covers are asked for one after another, and only for tiles that have been scrolled into view.
let queue: Promise<unknown> = Promise.resolve()

function Cover({ path }: { path: string }) {
  const box = useRef<HTMLSpanElement>(null)
  const [src, setSrc] = useState("")

  useEffect(() => {
    let alive = true
    const watcher = new IntersectionObserver((entries) => {
      if (!entries.some((e) => e.isIntersecting)) return
      watcher.disconnect()
      queue = queue.then(async () => {
        if (!alive) return
        const r = await api<{ src?: string }>("/api/phonecover", { path }).catch(() => null)
        if (alive && r?.src) setSrc(r.src)
      })
    })
    if (box.current) watcher.observe(box.current)
    return () => {
      alive = false
      watcher.disconnect()
    }
  }, [path])

  return (
    <span ref={box} className="grid size-full place-items-center bg-muted">
      {src ? <img src={src} alt="" className="size-full object-cover" /> : <Folder className="size-8 text-muted-foreground" />}
    </span>
  )
}

function FolderTile({ folder, checked, onToggle }: { folder: PhoneFolder; checked: boolean; onToggle: () => void }) {
  const kind = folder.videos === 0 ? "photo" : folder.videos === folder.files ? "video" : "file"
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={checked}
      title={folder.name}
      onClick={onToggle}
      className={cn("rounded-2xl border-2 p-1 text-left", checked ? "border-data bg-data/10" : "border-transparent hover:bg-accent")}
    >
      <span className="relative block aspect-square overflow-hidden rounded-xl">
        <Cover path={folder.path} />
        <span
          className={cn(
            "absolute top-2 left-2 grid size-5 place-items-center rounded-md border-2",
            checked ? "border-data bg-data text-black" : "border-white bg-black/50",
          )}
        >
          {checked && <Check className="size-3.5" strokeWidth={3} />}
        </span>
        {kind === "video" && (
          <span className="absolute top-2 right-2 grid size-6 place-items-center rounded-full bg-black/60 text-white">
            <Play className="size-3" fill="currentColor" />
          </span>
        )}
        <span className="absolute right-1.5 bottom-1.5 rounded-lg bg-black/65 px-2 py-0.5 text-xs font-bold text-white">{fmt(folder.bytes)}</span>
      </span>
      <span className="mt-1.5 block truncate px-1 text-sm font-semibold">{folder.name.split("/").pop()}</span>
      <span className="block px-1 text-xs text-muted-foreground">
        {folder.files.toLocaleString()} {kind}
        {folder.files === 1 ? "" : "s"}
      </span>
    </button>
  )
}

// Which folders to move: everything on the phone that holds photos or videos, biggest first.
export function PhoneFolders({ onCopy, error }: { onCopy: (folders: string[]) => void; error: string }) {
  const [folders, setFolders] = useState<PhoneFolder[] | null>(null)
  const [scan, setScan] = useState<ScanNumbers | null>(null)
  const [picked, setPicked] = useState<string[]>([])
  const [problem, setProblem] = useState("")
  const [round, setRound] = useState({ n: 0, fresh: false })

  // The PC side does the searching and keeps the result, so closing this box loses nothing.
  useEffect(() => {
    let alive = true
    setFolders(null)
    setProblem("")
    void (async () => {
      let fresh = round.fresh
      while (alive) {
        const r = await api<ScanNumbers & { state?: string; folders?: PhoneFolder[]; error?: string }>("/api/phonefolders", { fresh })
        if (!alive) return
        fresh = false
        if (r.state !== "scanning") {
          setScan(null)
          setProblem(r.error ?? "")
          setFolders(r.folders ?? [])
          return
        }
        setScan(r)
        await sleep(500)
      }
    })()
    return () => {
      alive = false
    }
  }, [round])

  const rescan = () => setRound((r) => ({ n: r.n + 1, fresh: true }))

  if (!folders)
    return scan ? (
      <ScanStats scan={scan} onCancel={() => void api("/api/phonescancancel")} />
    ) : (
      <div className="space-y-2 text-center">
        <p className="text-sm text-muted-foreground">Looking for photos and videos...</p>
        <Progress aria-label="Looking for photos and videos" />
      </div>
    )

  const chosen = folders.filter((f) => picked.includes(f.path))
  const bytes = chosen.reduce((sum, f) => sum + f.bytes, 0)
  const all = folders.reduce((sum, f) => sum + f.bytes, 0)
  const toggle = (path: string) => setPicked((cur) => (cur.includes(path) ? cur.filter((x) => x !== path) : [...cur, path]))

  return (
    <div className="space-y-3">
      {(problem || error) && (
        <p role="alert" className="rounded-xl bg-[var(--warning-bg)] p-3 text-sm">
          {problem || error}
        </p>
      )}
      {folders.length === 0 ? (
        <div className="text-center">
          {!problem && <p className="mb-2 text-sm text-muted-foreground">Nothing to show.</p>}
          <Button variant="outline" size="sm" onClick={rescan}>
            Look again
          </Button>
        </div>
      ) : (
        <>
          <div>
            <p className="text-2xl font-extrabold text-data tabular-nums">{fmt(bytes)}</p>
            <p className="text-xs text-muted-foreground">of {fmt(all)} selected</p>
            <div className="mt-2 flex h-3 gap-px overflow-hidden rounded-full bg-muted" aria-hidden>
              {chosen.map((f, i) => (
                <span key={f.path} className={SHADES[i % SHADES.length]} style={{ width: `${(f.bytes * 100) / all}%` }} />
              ))}
            </div>
          </div>
          <label className="flex cursor-pointer items-center gap-3 px-1 text-sm font-medium">
            <Checkbox
              checked={chosen.length === folders.length ? true : chosen.length > 0 ? "indeterminate" : false}
              onCheckedChange={() => setPicked(chosen.length === folders.length ? [] : folders.map((f) => f.path))}
            />
            Select all ({folders.length} folder{folders.length === 1 ? "" : "s"})
          </label>
          <div className="grid max-h-80 grid-cols-2 gap-1 overflow-y-auto">
            {folders.map((f) => (
              <FolderTile key={f.path} folder={f} checked={picked.includes(f.path)} onToggle={() => toggle(f.path)} />
            ))}
          </div>
          <Button className="w-full" disabled={chosen.length === 0} onClick={() => onCopy(picked)}>
            {chosen.length === 0 ? "Tick folders to copy" : `Choose where to copy ${fmt(bytes)}`}
          </Button>
          <Button variant="ghost" size="sm" className="w-full" onClick={rescan}>
            Search the phone again
          </Button>
        </>
      )}
    </div>
  )
}

interface Copied {
  id: number
  name: string
  size: number
  kind: "image" | "video"
  checked: boolean
}

// What landed on this PC. A file name opens it in the app's viewer.
function CopiedFiles({ dest }: { dest: string }) {
  const [list, setList] = useState<{ files: Copied[]; more: number } | null>(null)
  const [msg, setMsg] = useState("")

  useEffect(() => {
    void api<{ files: Copied[]; more: number }>("/api/phonecopied").then(setList)
  }, [])

  const openFolder = async () => {
    const r = await api<{ error?: string }>("/api/reveal", { path: dest })
    setMsg(r.error ?? "")
  }

  return (
    <div className="space-y-2 text-left">
      <Button variant="outline" className="w-full" onClick={() => void openFolder()}>
        <FolderOpen /> Open folder
      </Button>
      {msg && <p className="text-sm text-destructive">{msg}</p>}
      {list && list.files.length > 0 && (
        <ul className="max-h-48 overflow-y-auto rounded-xl border">
          {list.files.map((f) => (
            <li key={f.id}>
              <button type="button" onClick={() => view(f.id)} className="flex w-full items-center gap-3 px-3 py-2 text-left text-sm hover:bg-accent">
                {f.kind === "video" ? <FileVideo className="size-4 shrink-0 text-data" /> : <ImageIcon className="size-4 shrink-0 text-data" />}
                <span className="min-w-0 flex-1 truncate" title={f.name}>
                  {f.name}
                </span>
                {!f.checked && <span className="text-xs text-destructive">not checked</span>}
                <span className="text-xs text-muted-foreground tabular-nums">{fmt(f.size)}</span>
              </button>
            </li>
          ))}
          {list.more > 0 && <li className="px-3 py-2 text-xs text-muted-foreground">{list.more} more files are in the folder.</li>}
        </ul>
      )}
    </div>
  )
}

// A move from start to finish: copying, checking, then the separate delete and compress buttons.
export function PhoneMove({ move, onChange, onCompress }: { move: Move; onChange: () => Promise<void>; onCompress: (folder: string) => void }) {
  const [confirming, setConfirming] = useState(false)
  const [msg, setMsg] = useState("")
  const busy = move.state === "copying" || move.state === "checking" || move.state === "deleting"

  useEffect(() => {
    if (!busy) return
    let alive = true
    void (async () => {
      while (alive) {
        await sleep(700)
        await onChange()
      }
    })()
    return () => {
      alive = false
    }
  }, [busy, onChange])

  const call = async (path: string, body: object = {}) => {
    const r = await api<{ error?: string }>(path, body)
    setMsg(r.error ?? "")
    await onChange()
  }

  if (move.state === "deleting") {
    const total = move.delete_total ?? 0
    const gone = move.delete_done ?? 0
    return (
      <div className="space-y-3 text-center">
        <div className="rounded-xl border border-destructive/40 bg-destructive/10 p-4">
          <Trash2 className="mx-auto size-7 text-destructive" />
          <p className="mt-2 font-semibold">Deleting from your phone</p>
          <p className="text-3xl font-extrabold tabular-nums">{gone.toLocaleString()}</p>
          <p className="text-sm text-muted-foreground">of {total.toLocaleString()} files</p>
        </div>
        <Progress value={total ? (gone * 100) / total : undefined} />
        <div className="grid grid-cols-3 gap-2 text-xs text-muted-foreground">
          <span>
            <b className="block text-sm text-data tabular-nums">{fmt(move.deleted_bytes)}</b>freed
          </span>
          <span>
            <b className="block text-sm text-foreground tabular-nums">{move.rate ? Math.round(move.rate) : "..."}</b>files a second
          </span>
          <span>
            <b className="block text-sm text-foreground tabular-nums">{move.rate && gone ? fmtDur((total - gone) / move.rate) : "..."}</b>
            time left
          </span>
        </div>
        <p className="text-xs text-muted-foreground">Only files already copied and checked are removed.</p>
        <Button variant="outline" size="sm" onClick={() => void call("/api/phonecancel")}>
          Stop deleting
        </Button>
        <div className="text-left">
          <RunLog given={move.log ?? []} />
        </div>
      </div>
    )
  }

  if (busy) {
    const copying = move.state === "copying"
    const done = copying ? move.bytes_done : move.checked_bytes
    const total = copying ? move.bytes_total : move.check_total
    return (
      <div className="space-y-3 text-center">
        <p className="font-semibold">
          {copying ? "Copying to your PC" : move.adopting ? "Checking files already on your PC" : "Checking the last copies"}
        </p>
        <Progress value={!total ? undefined : Math.min(100, (done * 100) / total)} />
        <>
            <div className="flex justify-between text-sm tabular-nums">
              <span className="font-bold text-data">{total ? Math.floor(Math.min(100, (done * 100) / total)) : 0}%</span>
              <span>
                {fmt(done)} of {fmt(total)}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-2 text-xs text-muted-foreground">
              <span>
                <b className="block text-sm text-foreground tabular-nums">{move.speed ? `${fmt(move.speed)}/s` : "..."}</b>
                speed
              </span>
              <span>
                <b className="block text-sm text-foreground tabular-nums">{move.speed ? fmtDur((total - done) / move.speed) : "..."}</b>
                time left
              </span>
              <span>
                <b className="block text-sm text-foreground tabular-nums">
                  {copying ? `${Math.min(move.files_done + 1, move.files_total)}/${move.files_total}` : `${move.verified}/${move.files_total}`}
                </b>
                {copying ? "file" : "checked"}
              </span>
            </div>
            {copying && move.name && (
              <p className="truncate text-xs text-muted-foreground" title={move.name}>
                {move.name}
              </p>
            )}
            {copying && <p className="text-xs text-data tabular-nums">{move.verified.toLocaleString()} already checked</p>}
            <p className="text-xs text-muted-foreground">Keep your phone connected and your PC awake.</p>
            <div className="text-left">
              <RunLog given={move.log ?? []} />
            </div>
            <Button variant="outline" size="sm" onClick={() => void call("/api/phonecancel")}>
              Cancel
            </Button>
        </>
      </div>
    )
  }

  const deleted = move.state === "deleted"
  const removed = deleted || (move.deleted > 0 && move.state === "done")
  const ready = move.deletable ?? 0
  return (
    <div className="space-y-3 text-center">
      <div className="rounded-xl bg-data/15 p-4">
        <p className="text-2xl font-extrabold text-data">{fmt(removed ? move.deleted_bytes : move.verified_bytes)}</p>
        <p className="text-sm">
          {removed
            ? `${count(move.deleted)} deleted from your phone`
            : `${count(move.verified)} copied and checked, out of ${move.files_total}`}
        </p>
        <p className="mt-1 text-xs break-all text-muted-foreground">{move.dest}</p>
      </div>

      <CopiedFiles dest={move.dest} />

      {(move.error || msg) && (
        <p role="alert" className="rounded-xl bg-[var(--warning-bg)] p-3 text-sm">
          {move.error || msg}
        </p>
      )}
      {(move.cancelled || move.interrupted) && (
        <p className="text-sm text-muted-foreground">{move.interrupted ? "The last copy was interrupted." : "Cancelled."}</p>
      )}
      {!!move.unfinished && (
        <Button className="w-full" onClick={() => void call("/api/phoneresume")}>
          Resume ({count(move.unfinished)} left)
        </Button>
      )}
      {deleted && move.kept > 0 && (
        <p className="flex items-center justify-center gap-2 text-sm">
          <TriangleAlert className="size-4" /> {count(move.kept)} kept on your phone because something changed.
        </p>
      )}
      {!deleted && move.failed_count > 0 && (
        <details className="text-left text-sm">
          <summary className="cursor-pointer">{count(move.failed_count)} failed and stay on your phone</summary>
          <ul className="mt-2 max-h-32 space-y-1 overflow-y-auto text-muted-foreground">
            {move.failed.map((f) => (
              <li key={f.name} className="break-all">
                {f.name}: {f.why}
              </li>
            ))}
          </ul>
        </details>
      )}

      {move.verified > 0 && (
        <Button className="w-full" onClick={() => onCompress(move.dest)}>
          Compress them now
        </Button>
      )}
      {!deleted && ready > 0 && !confirming && (
        <Button variant="destructive" className="w-full" onClick={() => setConfirming(true)}>
          Delete {count(ready)} from phone
        </Button>
      )}
      {!deleted && confirming && (
        <div className="space-y-2 rounded-xl border border-destructive/40 p-3">
          <p className="text-sm font-semibold">
            Delete {count(ready)} ({fmt(move.deletable_bytes ?? 0)}) from your phone?
          </p>
          <p className="text-sm text-muted-foreground">This is permanent. There is no recycle bin.</p>
          <div className="flex justify-center gap-2">
            <Button variant="outline" size="sm" onClick={() => setConfirming(false)}>
              Keep them
            </Button>
            <Button
              variant="destructive"
              size="sm"
              onClick={() => {
                setConfirming(false)
                void call("/api/phonedelete", { count: ready })
              }}
            >
              Yes, delete
            </Button>
          </div>
        </div>
      )}
      <Button variant="ghost" size="sm" onClick={() => void call("/api/phonedismiss")}>
        Back to folders
      </Button>
    </div>
  )
}
