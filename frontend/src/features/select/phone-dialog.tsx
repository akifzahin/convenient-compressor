import { useCallback, useEffect, useState } from "react"
import { Smartphone, X } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { Input } from "@/shared/ui/input"
import { api, sleep } from "@/shared/lib/api"

interface Phone {
  serial: string
  state: "device" | "unauthorized" | "offline"
  name: string
}

interface PhoneStatus {
  adb: boolean
  devices: Phone[]
  error?: string
}

interface Reply {
  ok?: boolean
  error?: string
}

export function PhoneDialog({ onClose }: { onClose: () => void }) {
  const [status, setStatus] = useState<PhoneStatus | null>(null)
  const [pairAt, setPairAt] = useState("")
  const [code, setCode] = useState("")
  const [connectAt, setConnectAt] = useState("")
  const [msg, setMsg] = useState("")
  const [busy, setBusy] = useState(false)
  const [pct, setPct] = useState<number | null>(null)

  const refresh = useCallback(async () => {
    setStatus(await api<PhoneStatus>("/api/phonestatus"))
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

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

  const send = async (path: string, body: object, done: string) => {
    setBusy(true)
    setMsg("")
    const r = await api<Reply>(path, body)
    await refresh()
    setMsg(r.error ?? done)
    setBusy(false)
  }

  const phone = status?.devices.find((d) => d.state === "device")

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-5" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Move from Android"
        className="max-h-full w-full max-w-md overflow-y-auto rounded-2xl border bg-card p-6 text-left shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2">
          <Smartphone className="size-5 text-data" />
          <h2 className="display flex-1 text-xl font-bold">Move from Android</h2>
          <Button variant="ghost" size="icon" aria-label="Close" onClick={onClose}>
            <X />
          </Button>
        </div>

        {!status && <p className="mt-4 text-sm text-muted-foreground">Looking for your phone...</p>}

        {status && !status.adb && (
          <div className="mt-4 space-y-3">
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

        {phone && (
          <div className="mt-4 rounded-xl bg-data/15 p-4">
            <p className="font-medium text-data">Connected to {phone.name}</p>
            <p className="mt-1 text-sm text-muted-foreground">Choosing and moving files comes in the next update.</p>
          </div>
        )}

        {status?.adb && !phone && (
          <div className="mt-4 space-y-4 text-sm">
            <p className="text-muted-foreground">
              On your phone, turn on Developer options, then Wireless debugging. Use the same Wi-Fi as this PC.
            </p>
            {status.devices.some((d) => d.state === "unauthorized") && <p>Tap Allow on your phone.</p>}
            <div className="space-y-2">
              <p className="font-medium">First time: tap "Pair device with pairing code"</p>
              <Input aria-label="Pairing address" placeholder="Address, like 192.168.0.5:37123" value={pairAt} onChange={(e) => setPairAt(e.target.value)} />
              <Input aria-label="Pairing code" placeholder="6-digit code" inputMode="numeric" value={code} onChange={(e) => setCode(e.target.value)} />
              <Button disabled={busy || !pairAt || !code} onClick={() => send("/api/phonepair", { address: pairAt, code }, "Paired. Press Check again, or connect below.")}>
                Pair
              </Button>
            </div>
            <div className="space-y-2">
              <p className="font-medium">Then: the address on the Wireless debugging screen</p>
              <Input aria-label="Phone address" placeholder="It differs from the pairing one" value={connectAt} onChange={(e) => setConnectAt(e.target.value)} />
              <Button disabled={busy || !connectAt} onClick={() => send("/api/phoneconnect", { address: connectAt }, "")}>
                Connect
              </Button>
            </div>
            <Button variant="outline" disabled={busy} onClick={refresh}>
              Check again
            </Button>
          </div>
        )}

        {(msg || status?.error) && (
          <p role="status" className="mt-3 text-sm">
            {msg || status?.error}
          </p>
        )}
      </div>
    </div>
  )
}
