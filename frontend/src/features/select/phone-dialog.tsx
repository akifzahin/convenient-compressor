import { useCallback, useEffect, useState } from "react"
import { Download, TriangleAlert, X } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Input } from "@/shared/ui/input"
import { Progress } from "@/shared/ui/progress"
import { AndroidIcon } from "@/features/select/android-icon"
import { api, sleep } from "@/shared/lib/api"
import { useApp } from "@/shared/lib/store"
import { FolderBrowser } from "@/shared/components/folder-browser"
import { PhoneFolders, PhoneMove, type Move } from "@/features/select/phone-files"

interface Phone {
  serial: string
  state: "device" | "unauthorized" | "offline"
  name: string
}

interface PhoneStatus {
  adb: boolean
  devices: Phone[]
  error?: string
  note?: string
  failed?: boolean
  can_update?: boolean
}

interface Reply {
  ok?: boolean
  error?: string
}

const SETUP = [
  ["Unlock developer mode", 'Settings, About phone. Tap "Build number" 7 times.'],
  ["Turn on Wireless debugging", "Settings, Developer options. Use the same Wi-Fi as this PC."],
]

const GIVE_UP_AFTER = 60_000 // show an error if the phone has not connected by then

function Qr({ rows }: { rows: string[] }) {
  const size = rows.length + 8
  const d = rows.flatMap((row, y) => [...row].map((c, x) => (c === "1" ? `M${x + 4} ${y + 4}h1v1h-1z` : ""))).join("")
  return (
    <svg viewBox={`0 0 ${size} ${size}`} role="img" aria-label="Pairing QR code" shapeRendering="crispEdges" className="mx-auto size-52 rounded-xl bg-white">
      <path d={d} fill="#000" />
    </svg>
  )
}

export function PhoneDialog({ onClose, onCompress }: { onClose: () => void; onCompress: (folder: string) => void }) {
  const [status, setStatus] = useState<PhoneStatus | null>(null)
  const [qr, setQr] = useState<string[] | null>(null)
  const [code, setCode] = useState("")
  const [address, setAddress] = useState("")
  const [msg, setMsg] = useState("")
  const [busy, setBusy] = useState(false)
  const [pct, setPct] = useState<number | null>(null)

  const [slow, setSlow] = useState(false)
  const [attempt, setAttempt] = useState(0)

  const [move, setMove] = useState<Move | null>(null)
  const [picked, setPicked] = useState<string[] | null>(null) // folders waiting for a place on this PC
  const [copyError, setCopyError] = useState("")

  const phone = status?.devices.find((d) => d.state === "device")
  const moving = !!move && move.state !== "idle"
  const working = !!move && ["copying", "checking", "deleting"].includes(move.state)
  // A saved move can be resumed only with the phone connected, so the QR code stays on offer beside it.
  const waiting = !!status?.adb && !phone && !working
  const problem = waiting && (status.failed || status.error || slow)

  const refresh = useCallback(async () => {
    setStatus(await api<PhoneStatus>("/api/phonestatus"))
  }, [])

  // A move keeps going when this box is closed, so ask how it stands on opening.
  const refreshMove = useCallback(async () => {
    setMove(await api<Move>("/api/phonecopystatus"))
  }, [])
  useEffect(() => {
    void refreshMove()
  }, [refreshMove])

  const copy = async (dest: string) => {
    const folders = picked
    setPicked(null)
    const r = await api<Reply>("/api/phonecopy", { folders, dest })
    setCopyError(r.error ?? "")
    await refreshMove()
  }

  // Look again every two seconds until the phone shows up, so there is nothing to press after scanning.
  useEffect(() => {
    let alive = true
    void (async () => {
      while (alive) {
        await refresh()
        await sleep(2000)
      }
    })()
    return () => {
      alive = false
    }
  }, [refresh])

  useEffect(() => {
    if (waiting) void api<{ qr: string[] }>("/api/phoneqr").then((r) => setQr(r.qr))
  }, [waiting])

  useEffect(() => {
    setSlow(false)
    if (!waiting) return
    const timer = window.setTimeout(() => setSlow(true), GIVE_UP_AFTER)
    return () => window.clearTimeout(timer)
  }, [waiting, attempt])

  const retry = async () => {
    setMsg("")
    setQr(null)
    setAttempt((n) => n + 1)
    const r = await api<{ qr: string[] }>("/api/phonereset")
    setQr(r.qr)
    await refresh()
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !picked && useApp.getState().viewing === null) onClose()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [onClose, picked])

  const install = async () => {
    setMsg("")
    setPct(0)
    await api("/api/phoneinstall")
    for (;;) {
      await sleep(500)
      const s = await api<{ state: string; pct: number; error: string }>("/api/phoneinstallstatus")
      setPct(s.pct)
      if (s.state !== "running") {
        setMsg(s.error)
        break
      }
    }
    setPct(null)
    await refresh()
  }

  const pair = async () => {
    setBusy(true)
    setMsg("")
    const r = await api<Reply>("/api/phonepair", { code, address })
    await refresh()
    setMsg(r.error ?? "Paired. Connecting...")
    setBusy(false)
  }

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-5">
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Move from Android"
        className="max-h-full w-full max-w-sm overflow-y-auto rounded-2xl border bg-card p-6 text-left shadow-xl"
      >
        <div className="flex items-center gap-3">
          <span className="grid size-10 place-items-center rounded-xl bg-data/15 text-data">
            <AndroidIcon className="size-6" />
          </span>
          <h2 className="display flex-1 text-xl font-bold">Move from Android</h2>
          <Button variant="ghost" size="icon" aria-label="Close" onClick={onClose}>
            <X />
          </Button>
        </div>

        {!status && (
          <div className="mt-6 space-y-2 text-center">
            <p className="text-sm text-muted-foreground">Looking for your phone...</p>
            <Progress aria-label="Looking for your phone" />
          </div>
        )}

        {status && !status.adb && (
          <div className="mt-6 space-y-3 text-center">
            <Download className="mx-auto size-10 text-data" />
            <p className="text-sm text-muted-foreground">
              This needs a small free tool from Google. Downloading it means you accept the{" "}
              <a className="underline" href="https://developer.android.com/studio/terms" target="_blank" rel="noreferrer">
                Android SDK terms
              </a>
              .
            </p>
            <Button disabled={pct !== null} onClick={install}>
              {pct === null ? "Download the tool" : `Downloading ${pct}%`}
            </Button>
          </div>
        )}

        {waiting && (
          <div className="mt-6 space-y-4 text-center">
            <div>
              <p className="font-semibold">Scan to connect</p>
              <p className="text-sm text-muted-foreground">Wireless debugging, then "Pair device with QR code"</p>
            </div>
            {qr && <Qr rows={qr} />}
            {status.devices.some((d) => d.state === "unauthorized") && <p className="text-sm">Tap Allow on your phone.</p>}
            {problem ? (
              <div role="alert" className="space-y-2 rounded-xl bg-[var(--warning-bg)] p-4 text-sm">
                <p className="flex items-center justify-center gap-2 font-semibold">
                  <TriangleAlert className="size-4" /> Couldn't connect to your phone
                </p>
                <p>{status.error || status.note || "Check that your phone and PC are on the same Wi-Fi, then try again."}</p>
                <div className="flex flex-wrap justify-center gap-2">
                  {status.can_update && (
                    <Button size="sm" disabled={pct !== null} onClick={() => install().then(retry)}>
                      {pct === null ? "Download the latest tool" : `Downloading ${pct}%`}
                    </Button>
                  )}
                  <Button variant="outline" size="sm" onClick={retry}>
                    Try again
                  </Button>
                </div>
                {status.can_update && (
                  <p className="text-xs text-muted-foreground">
                    Downloading means you accept the{" "}
                    <a className="underline" href="https://developer.android.com/studio/terms" target="_blank" rel="noreferrer">
                      Android SDK terms
                    </a>
                    .
                  </p>
                )}
              </div>
            ) : (
              <div className="space-y-2">
                <p className="text-sm text-muted-foreground">Waiting for your phone</p>
                <Progress aria-label="Waiting for your phone" />
              </div>
            )}

            <details className="border-t pt-3 text-left text-sm">
              <summary className="cursor-pointer text-muted-foreground">First time? Set up your phone</summary>
              <ol className="mt-3 space-y-3">
                {SETUP.map(([title, how], i) => (
                  <li key={title} className="flex gap-3">
                    <span className="grid size-6 shrink-0 place-items-center rounded-full bg-data/15 text-xs font-bold text-data">{i + 1}</span>
                    <div>
                      <p className="font-medium">{title}</p>
                      <p className="text-muted-foreground">{how}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </details>
            <details className="text-left text-sm">
              <summary className="cursor-pointer text-muted-foreground">QR not working? Use the 6-digit code</summary>
              <div className="mt-3 space-y-2">
                <p className="text-muted-foreground">On your phone, tap "Pair device with pairing code".</p>
                <Input aria-label="Pairing code" placeholder="6-digit code" inputMode="numeric" value={code} onChange={(e) => setCode(e.target.value)} />
                <Input aria-label="Pairing address" placeholder="Address, only if it can't be found" value={address} onChange={(e) => setAddress(e.target.value)} />
                <Button disabled={busy || !code} onClick={pair}>
                  Pair
                </Button>
              </div>
            </details>
          </div>
        )}

        {phone && (
          <p className="mt-4 text-center text-sm font-semibold text-data">Connected to {phone.name}</p>
        )}
        {moving && (
          <div className="mt-4">
            <PhoneMove move={move} onChange={refreshMove} onCompress={onCompress} />
          </div>
        )}
        {phone && move && !moving && (
          <div className="mt-4">
            <PhoneFolders
              error={copyError}
              onCopy={(folders) => {
                setCopyError("")
                setPicked(folders)
              }}
            />
          </div>
        )}
        {picked && <FolderBrowser title="Copy to which folder?" onPick={(p) => void copy(p)} onClose={() => setPicked(null)} />}

        {msg && (
          <p role="status" className="mt-3 text-center text-sm">
            {msg}
          </p>
        )}
      </div>
    </div>
  )
}
