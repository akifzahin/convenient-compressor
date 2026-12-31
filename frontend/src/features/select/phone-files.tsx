import { useEffect, useState } from "react"
import { FileVideo, Folder, FolderOpen, Image as ImageIcon, TriangleAlert } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Checkbox } from "@/shared/ui/checkbox"
import { Progress } from "@/shared/ui/progress"
import { ScanStats, type ScanNumbers } from "@/shared/components/scan-panel"
import { api, sleep } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"
import { view } from "@/shared/lib/store"

interface PhoneFolder {
  path: string
  name: string
  files: number
  bytes: number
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
  deleted: number
  deleted_bytes: number
  kept: number
}

const count = (n: number) => `${n} file${n === 1 ? "" : "s"}`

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
          <label className="flex cursor-pointer items-center gap-3 px-3 text-sm font-medium">
            <Checkbox
              checked={chosen.length === folders.length ? true : chosen.length > 0 ? "indeterminate" : false}
              onCheckedChange={() => setPicked(chosen.length === folders.length ? [] : folders.map((f) => f.path))}
            />
            Select all ({folders.length} folder{folders.length === 1 ? "" : "s"})
          </label>
          <ul className="max-h-64 overflow-y-auto rounded-xl border">
            {folders.map((f) => (
              <li key={f.path}>
                <label className="flex cursor-pointer items-center gap-3 px-3 py-2 hover:bg-accent">
                  <Checkbox checked={picked.includes(f.path)} onCheckedChange={() => toggle(f.path)} />
                  <Folder className="size-4 shrink-0 text-data" />
                  <span className="min-w-0 flex-1 truncate text-sm" title={f.name}>
                    {f.name}
                  </span>
                  <span className="text-right text-xs text-muted-foreground tabular-nums">
                    {fmt(f.bytes)}
                    <br />
                    {count(f.files)}
                  </span>
                </label>
              </li>
            ))}
          </ul>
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

  if (busy) {
    const copying = move.state === "copying"
    const done = copying ? move.bytes_done : move.checked_bytes
    const total = copying ? move.bytes_total : move.check_total
    return (
      <div className="space-y-3 text-center">
        <p className="font-semibold">
          {copying ? "Copying to your PC" : move.state === "checking" ? "Checking every copy" : "Deleting from your phone"}
        </p>
        <Progress value={move.state === "deleting" || !total ? undefined : Math.min(100, (done * 100) / total)} />
        {move.state !== "deleting" && (
          <>
            <p className="text-sm text-muted-foreground tabular-nums">
              {fmt(done)} of {fmt(total)}
              {copying && `, file ${Math.min(move.files_done + 1, move.files_total)} of ${move.files_total}`}
            </p>
            <p className="text-xs text-muted-foreground">Keep your phone on the same Wi-Fi.</p>
            <Button variant="outline" size="sm" onClick={() => void call("/api/phonecancel")}>
              Cancel
            </Button>
          </>
        )}
      </div>
    )
  }

  const deleted = move.state === "deleted"
  return (
    <div className="space-y-3 text-center">
      <div className="rounded-xl bg-data/15 p-4">
        <p className="text-2xl font-extrabold text-data">{fmt(deleted ? move.deleted_bytes : move.verified_bytes)}</p>
        <p className="text-sm">
          {deleted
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
      {move.cancelled && <p className="text-sm text-muted-foreground">Cancelled. Copying again skips what is already there.</p>}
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
      {!deleted && move.verified > 0 && !confirming && (
        <Button variant="destructive" className="w-full" onClick={() => setConfirming(true)}>
          Delete {count(move.verified)} from phone
        </Button>
      )}
      {!deleted && confirming && (
        <div className="space-y-2 rounded-xl border border-destructive/40 p-3">
          <p className="text-sm font-semibold">
            Delete {count(move.verified)} ({fmt(move.verified_bytes)}) from your phone?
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
                void call("/api/phonedelete", { count: move.verified })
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
