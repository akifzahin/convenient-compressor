import { useCallback, useEffect, useState, type ReactNode } from "react"
import { Check, ChevronRight, Download, QrCode, X } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Input } from "@/shared/ui/input"
import { AndroidIcon } from "@/features/select/android-icon"
import { api, sleep } from "@/shared/lib/api"
import { cn } from "@/shared/lib/utils"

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
}

interface Reply {
  ok?: boolean
  error?: string
}

const STEPS = ["Get the tool", "Pair your phone", "Connected"]

function Stepper({ at }: { at: number }) {
  return (
    <ol className="mt-5 flex items-center gap-2">
      {STEPS.map((label, i) => (
        <li key={label} aria-current={i === at ? "step" : undefined} className="flex flex-1 flex-col items-center gap-1.5 text-center">
          <span
            className={cn(
              "grid size-8 place-items-center rounded-full border-2 text-sm font-bold",
              i < at || at === 2 ? "border-data bg-data text-white dark:text-black" : i === at ? "border-data text-data" : "text-muted-foreground",
            )}
          >
            {i < at || at === 2 ? <Check className="size-4" /> : i + 1}
          </span>
          <span className={cn("text-xs", i === at ? "font-semibold" : "text-muted-foreground")}>{label}</span>
        </li>
      ))}
    </ol>
  )
}

// A small picture of the phone's settings row to tap.
function Tap({ n, path, children }: { n: number; path: string; children: ReactNode }) {
  return (
    <li className="flex gap-3">
      <span className="grid size-6 shrink-0 place-items-center rounded-full bg-data/15 text-xs font-bold text-data">{n}</span>
      <div className="min-w-0 flex-1">
        <p className="text-xs text-muted-foreground">{path}</p>
        <div className="mt-1 flex items-center justify-between gap-2 rounded-lg border bg-muted/50 px-3 py-2 text-sm font-medium">
          {children}
          <ChevronRight className="size-4 shrink-0 text-muted-foreground" />
        </div>
      </div>
    </li>
  )
}

function Qr({ rows }: { rows: string[] }) {
  const size = rows.length + 8
  const d = rows.flatMap((row, y) => [...row].map((c, x) => (c === "1" ? `M${x + 4} ${y + 4}h1v1h-1z` : ""))).join("")
  return (
    <svg viewBox={`0 0 ${size} ${size}`} role="img" aria-label="Pairing QR code" shapeRendering="crispEdges" className="mx-auto size-52 rounded-xl bg-white">
      <path d={d} fill="#000" />
    </svg>
  )
}

export function PhoneDialog({ onClose }: { onClose: () => void }) {
  const [status, setStatus] = useState<PhoneStatus | null>(null)
  const [qr, setQr] = useState<string[] | null>(null)
  const [code, setCode] = useState("")
  const [address, setAddress] = useState("")
  const [msg, setMsg] = useState("")
  const [busy, setBusy] = useState(false)
  const [pct, setPct] = useState<number | null>(null)

  const phone = status?.devices.find((d) => d.state === "device")
  const step = phone ? 2 : status?.adb ? 1 : 0
  const waiting = step === 1

  const refresh = useCallback(async () => {
    setStatus(await api<PhoneStatus>("/api/phonestatus"))
  }, [])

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
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [onClose])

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
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-5" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Move from Android"
        className="max-h-full w-full max-w-lg overflow-y-auto rounded-2xl border bg-card p-6 text-left shadow-xl"
        onClick={(e) => e.stopPropagation()}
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

        <Stepper at={step} />

        {!status && <p className="mt-5 text-center text-sm text-muted-foreground">Looking for your phone...</p>}

        {status && step === 0 && (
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

        {step === 1 && (
          <div className="mt-6 space-y-5">
            <ol className="space-y-3">
              <Tap n={1} path="Only once: Settings, About phone">
                Tap "Build number" 7 times
              </Tap>
              <Tap n={2} path="Settings, Developer options (same Wi-Fi as this PC)">
                Turn on "Wireless debugging" and open it
              </Tap>
              <Tap n={3} path="Wireless debugging">
                <span className="flex items-center gap-2">
                  <QrCode className="size-4" /> Pair device with QR code
                </span>
              </Tap>
            </ol>
            {qr && <Qr rows={qr} />}
            <p className="text-center text-sm text-muted-foreground">Scan this. It connects by itself, with nothing to type.</p>
            {status?.note && <p className="text-center text-sm font-medium">{status.note}</p>}
            {status?.devices.some((d) => d.state === "unauthorized") && <p className="text-center text-sm">Tap Allow on your phone.</p>}
            <details className="text-sm">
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
          <div className="mt-6 rounded-xl bg-data/15 p-6 text-center">
            <AndroidIcon className="mx-auto size-12 text-data" />
            <p className="mt-2 text-lg font-bold text-data">Connected to {phone.name}</p>
            <p className="mt-1 text-sm text-muted-foreground">Choosing and moving files comes in the next update.</p>
          </div>
        )}

        {(msg || status?.error) && (
          <p role="status" className="mt-3 text-center text-sm">
            {msg || status?.error}
          </p>
        )}
      </div>
    </div>
  )
}
