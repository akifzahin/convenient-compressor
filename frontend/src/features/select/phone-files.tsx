import { useCallback, useEffect, useState } from "react"
import { Folder, TriangleAlert } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Checkbox } from "@/shared/ui/checkbox"
import { Progress } from "@/shared/ui/progress"
import { api, sleep } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"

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
  const [picked, setPicked] = useState<string[]>([])
  const [problem, setProblem] = useState("")

  const load = useCallback(async () => {
    setFolders(null)
    setProblem("")
    const r = await api<{ folders?: PhoneFolder[]; error?: string }>("/api/phonefolders")
    setProblem(r.error ?? "")
    setFolders(r.folders ?? [])
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  if (!folders)
    return (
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
          {!problem && <p className="mb-2 text-sm text-muted-foreground">No photos or videos found.</p>}
          <Button variant="outline" size="sm" onClick={load}>
            Look again
          </Button>
        </div>
      ) : (
        <>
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
        </>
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
